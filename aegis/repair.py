"""Independent candidate-build verification. No generated patch is applied."""
import hashlib
import re
import shutil
import subprocess
from pathlib import Path, PurePosixPath
from .engine import RunSpec, execute
from .replay import recorded_actions
from .adb import inspect_apk,serial_name

def verify_candidate(store,bridge,source,serial,apk,authorized,cancel=None,notify=lambda _:None):
    serial_name(serial)
    if not authorized or not serial.startswith("emulator-"):
        raise ValueError("Candidate verification requires a disposable authorized emulator")
    original=store.report(source);run=original["run"];spec=run["spec"]
    if original.get("ledger_integrity")=="mismatch" or not original["evidence_integrity"]:
        raise ValueError("Source evidence integrity failed")
    if run["state"]!="failed" or not any(e["kind"]=="finding" and e["payload"].get("type")=="explicit_contract_failure" for e in original["events"]):
        raise ValueError("Source run must contain a confirmed explicit contract failure")
    if spec.get("scenario","baseline")!="baseline" or not spec.get("expected_text"):
        raise ValueError("Candidate verification requires a baseline explicit final-text contract")
    actions=recorded_actions(original)
    if len(actions)!=spec["steps"]:raise ValueError("Source action budget was not reached")
    if inspect_apk(apk)!=run["package"]:raise ValueError("Candidate package does not match source")
    with Path(apk).open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    if not spec.get("apk_sha256") or digest==spec["apk_sha256"]:
        raise ValueError("Candidate must be a different APK from a digest-verified source")
    identity=next((e["payload"] for e in original["events"] if e["kind"]=="device"),None)
    if not identity or not identity.get("fingerprint"):raise ValueError("Source device build not recorded")
    candidate=RunSpec(serial,run["package"],str(apk),len(actions),spec.get("seed",42),True,spec["expected_text"],True)
    rid=execute(candidate,store,bridge,cancel,notify,replay_actions=actions,source_run=source,
                expected_device=identity,expected_apk_digest=digest)
    new=store.report(rid)
    matched=sum(e["kind"]=="replay_match" for e in new["events"])
    passed=any(e["kind"]=="verdict" and e["payload"].get("outcome")=="pass" for e in new["events"])
    outcome="verified_for_contract" if new["run"]["state"]=="observed" and new["evidence_integrity"] and new.get("ledger_integrity")=="verified" and matched==len(actions) and passed else "not_verified"
    return {"source":source,"candidate":rid,"source_apk":spec["apk_sha256"],"candidate_apk":digest,
            "matched_actions":matched,"expected_actions":len(actions),"outcome":outcome,
            "scope":"One explicit contract on a matched observed route; no full regression or source-to-binary proof."}

def validate_patch_text(text):
    if len(text.encode("utf-8"))>256*1024 or "\0" in text:raise ValueError("Patch exceeds limits")
    if any(line.startswith(("GIT binary patch","Binary files ","rename from ","rename to ","copy from ","copy to ","old mode ","new mode ","new file mode ","deleted file mode ")) for line in text.splitlines()):
        raise ValueError("Only text modifications to existing files are supported")
    files=set()
    for line in text.splitlines():
        if line.startswith(("--- ","+++ ")):
            name=line[4:].split("\t",1)[0]
            if not re.fullmatch(r"[ab]/[A-Za-z0-9_./ -]+",name):raise ValueError("Unsupported patch path")
            path=PurePosixPath(name[2:])
            if any(p in (".","..",".git") for p in path.parts) or path.is_absolute():raise ValueError("Unsafe patch path")
            files.add(str(path))
    if not files or len(files)>10:raise ValueError("Choose a patch modifying 1–10 existing text files")
    return sorted(files)

def check_patch(repository,patch):
    root=Path(repository).resolve();p=Path(patch).resolve()
    if not p.is_file() or p.stat().st_size>256*1024:raise ValueError("Select a text patch under 256 KiB")
    text=p.read_text(encoding="utf-8");files=validate_patch_text(text)
    exe=shutil.which("git")
    if not exe:raise RuntimeError("Git not found")
    for name in files:
        target=root/name
        if not target.is_file() or not target.resolve().is_relative_to(root):raise ValueError("Patch path is not an existing file inside the repository")
    # stdin removes path replacement race. --check does not apply a patch.
    proc=subprocess.run([exe,"-C",str(root),"-c","core.fsmonitor=false","apply","--check","--whitespace=error","-"],
                        input=text.encode(),capture_output=True,timeout=30)
    return {"status":"applicable" if proc.returncode==0 else "rejected","files":files,
            "diagnostic":proc.stderr.decode("utf-8","replace")[:2000],
            "scope":"Git applicability only. No patch applied, build executed or defect verified."}
