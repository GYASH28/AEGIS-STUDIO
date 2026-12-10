"""Portable offline evidence export. No network or automatic sharing."""
import json
import os
import uuid
from pathlib import Path
import zipfile
import hashlib
import re
from .store import evidence_refs, chain_status

def export_bundle(store,run,destination):
    report=store.report(run)
    if not report["evidence_integrity"] or report.get("ledger_integrity")=="mismatch":
        raise ValueError("Corrupted or missing evidence; export refused")
    if report["run"]["state"]=="running":
        raise ValueError("Wait for the run to finish before exporting")
    hashes=set(evidence_refs(report["events"]))
    destination=Path(destination).expanduser().resolve()
    if destination.exists():
        raise FileExistsError("Choose a new bundle filename")
    temporary=destination.with_name(destination.name+"."+uuid.uuid4().hex+".tmp")
    try:
        with zipfile.ZipFile(temporary,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            z.writestr("report.json",json.dumps(report,indent=2,ensure_ascii=False))
            z.writestr("manifest.json",json.dumps({"schema":1,"run":run,"sha256":sorted(hashes),
                      "privacy":"May contain sensitive screenshots and UI text. Review before sharing."}))
            for digest in sorted(hashes):
                z.writestr("blobs/"+digest,store.get(digest))
        # Exclusive creation guards against an accidental overwrite race.
        with temporary.open("rb") as src, destination.open("xb") as out:
            import shutil
            try:
                shutil.copyfileobj(src,out);out.flush();os.fsync(out.fileno())
            except BaseException:
                out.close();destination.unlink(missing_ok=True);raise
    finally:
        temporary.unlink(missing_ok=True)
    return destination

def verify_bundle(path):
    """Verify untrusted bundles without extracting paths or executing anything."""
    with zipfile.ZipFile(path) as z:
        infos=z.infolist()
        names=[i.filename for i in infos]
        if len(names)>1000 or len(names)!=len(set(names)) or sum(i.file_size for i in infos)>300*1024*1024:
            raise ValueError("Bundle inventory exceeds limits or contains duplicates")
        for n in names:
            if n not in ("report.json","manifest.json") and not re.fullmatch(r"blobs/[0-9a-f]{64}",n):
                raise ValueError("Unexpected bundle entry")
        for n in ("report.json","manifest.json"):
            if z.getinfo(n).file_size>8*1024*1024:raise ValueError("Bundle metadata exceeds limit")
        report=json.loads(z.read("report.json"));manifest=json.loads(z.read("manifest.json"))
        if report["schema"]!=1 or manifest["schema"]!=1 or manifest["run"]!=report["run"]["id"]:
            raise ValueError("Bundle schema or run identity mismatch")
        events=report["events"]
        if not events or [e["seq"] for e in events]!=list(range(1,len(events)+1)) or any(e["run_id"]!=manifest["run"] for e in events):
            raise ValueError("Event sequence mismatch")
        if events[0]["kind"]!="started" or events[-1]["kind"]!="finished" or events[-1]["payload"]["state"]!=report["run"]["state"]:
            raise ValueError("Bundle terminal state mismatch")
        ledger=chain_status(events)
        if ledger=="mismatch" or report.get("ledger_integrity",ledger)!=ledger:raise ValueError("Ledger chain mismatch")
        refs=set(evidence_refs(events))
        if refs!=set(manifest["sha256"]) or set(names)!={"report.json","manifest.json"}|{"blobs/"+d for d in refs}:
            raise ValueError("Bundle evidence inventory mismatch")
        for digest in refs:
            h=hashlib.sha256()
            with z.open("blobs/"+digest) as src:
                while chunk:=src.read(1024*1024):h.update(chunk)
            if h.hexdigest()!=digest:raise ValueError("Evidence digest mismatch")
        return {"run":manifest["run"],"verified_blobs":len(refs),"integrity":"verified",
                "ledger_integrity":ledger,"authenticity":"not_authenticated","scope":"Checks internal consistency, not authorship or truth of original observations"}
