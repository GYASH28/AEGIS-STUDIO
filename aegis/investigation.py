"""Local investigation utilities: replay plans and read-only trusted Git inspection."""
import json
import shutil
import subprocess
from pathlib import Path

def reproduction_plan(report):
    run=report["run"];spec=run["spec"]
    events=report["events"]
    return {"schema":1,"source_run":run["id"],"package":run["package"],"serial":run["serial"],
            "state":run["state"],"apk_sha256":spec.get("apk_sha256"),
            "seed":spec.get("seed"),"expected_text":spec.get("expected_text"),
            "actions":[e["payload"] for e in events if e["kind"]=="action"],
            "observations":[e["payload"] for e in events if e["kind"]=="observation"],
            "constraints":"Manual reproduction plan, not a runnable script. Reset the fixture explicitly and verify build, device, target and state before each action."}

def inspect_git(path):
    exe=shutil.which("git")
    if not exe:raise RuntimeError("Git was not found on PATH")
    root=Path(path).resolve()
    if not root.is_dir():raise ValueError("Choose a trusted local Git repository")
    def run(args):
        p=subprocess.run([exe,"--no-pager","-c","core.fsmonitor=false","-C",str(root),*args],
                         capture_output=True,timeout=25,check=False)
        if p.returncode:raise RuntimeError(p.stderr.decode("utf-8","replace")[:500] or "Git inspection failed")
        raw=p.stdout
        return raw[:500000].decode("utf-8","replace")+("\n[Output truncated]" if len(raw)>500000 else "")
    return {"status":run(["status","--short"]),"unstaged":run(["diff","--no-ext-diff","--no-textconv","--"]),
            "staged":run(["diff","--cached","--no-ext-diff","--no-textconv","--"])}
