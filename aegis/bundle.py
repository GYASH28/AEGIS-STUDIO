"""Portable offline evidence export. No network or automatic sharing."""
import json
import os
import uuid
from pathlib import Path
import zipfile

def export_bundle(store,run,destination):
    report=store.report(run)
    if not report["evidence_integrity"]:
        raise ValueError("Corrupted or missing evidence; export refused")
    if report["run"]["state"]=="running":
        raise ValueError("Wait for the run to finish before exporting")
    hashes=set()
    for e in report["events"]:
        if e["kind"]=="observation":
            hashes.update(e["payload"][k] for k in ("screenshot","hierarchy"))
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
