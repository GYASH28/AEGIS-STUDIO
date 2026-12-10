"""Defensive APK inspection only; never installs, extracts or executes the APK."""
from pathlib import Path
import hashlib
import re
import shutil
import subprocess
import zipfile
from .adb import inspect_apk,sdk_tool

def manifest_checks(raw):
    # Explicit attributes only. Absence is unknown/default, not evidence of safety.
    attributes={}
    active=False;level=-1
    for line in raw.splitlines():
        stripped=line.lstrip();indent=len(line)-len(stripped)
        if stripped.startswith("E: "):
            name=stripped[3:].split()[0]
            if active and indent<=level:active=False
            if name=="application":active=True;level=indent
            elif active and indent>level:active=False
        if active and stripped.startswith("A: android:"):
            m=re.match(r"A: android:(debuggable|allowBackup|usesCleartextTraffic)(?:\([^)]*\))?=(.*)",stripped)
            if m:
                value=m.group(2)
                if re.search(r"(?:\btrue\b|\(type 0x12\)0xffffffff)",value):attributes[m.group(1)]=True
                elif re.search(r"(?:\bfalse\b|\(type 0x12\)0x0\b)",value):attributes[m.group(1)]=False
    result=[]
    for field,ref in [
        ("debuggable","MASTG-TEST-0226"),("allowBackup","MASTG-TEST-0262"),("usesCleartextTraffic","MASTG-TEST-0235")]:
        value=attributes.get(field)
        result.append({"control":field,"reference":ref,"explicit_value":value,
                       "status":"review" if value is True else "explicitly_disabled" if value is False else "unknown_or_default",
                       "scope":"Explicit manifest attribute only; not runtime behavior or complete MASTG assessment"})
    return result

def invoke(args,timeout=45):
    p=subprocess.run(args,capture_output=True,timeout=timeout,check=False)
    if len(p.stdout)+len(p.stderr)>4*1024*1024:raise ValueError("SDK output exceeds budget")
    return p.returncode,p.stdout.decode("utf-8","replace"),p.stderr.decode("utf-8","replace")

def audit(path):
    path=Path(path).resolve()
    if not path.is_file() or path.suffix.lower()!=".apk" or path.stat().st_size>512*1024*1024:raise ValueError("Select APK under 512 MiB")
    pkg=inspect_apk(path)
    with path.open("rb") as stream:digest=hashlib.file_digest(stream,"sha256").hexdigest()
    with zipfile.ZipFile(path) as archive:
        entries=archive.infolist()
        if len(entries)>100000:raise ValueError("APK inventory exceeds entry budget")
        names=[i.filename for i in entries]
        archive_review={"entries":len(names),"expanded_bytes":sum(i.file_size for i in entries),
                        "duplicate_names":len(names)-len(set(names)),
                        "dex_files":sum(bool(re.fullmatch(r"classes(?:\d+)?\.dex",n)) for n in names),
                        "native_libraries":sum(n.startswith("lib/") and n.endswith(".so") for n in names)}
    aapt=sdk_tool("aapt")
    code,raw,err=invoke([aapt,"dump","xmltree",str(path),"AndroidManifest.xml"])
    if code:raise RuntimeError("Manifest inspection failed: "+err[:500])
    signer=sdk_tool("apksigner")
    command=None
    if signer and not signer.lower().endswith((".bat",".cmd")):command=[signer]
    elif aapt:
        jar=Path(aapt).parent/"lib"/"apksigner.jar";java=shutil.which("java")
        if jar.is_file() and java:command=[java,"-jar",str(jar)]
    if command:
        try:
            code,out,err=invoke(command+["verify","--verbose","--print-certs",str(path)])
            signature={"status":"verified" if code==0 else "verification_not_successful",
                       "certificate_sha256":re.findall(r"certificate SHA-256 digest:\s*([0-9a-fA-F]+)",out),
                       "diagnostic":(err or out)[:1200]}
        except (OSError,subprocess.SubprocessError,ValueError) as exc:signature={"status":"unavailable","reason":str(exc)[:500]}
    else:signature={"status":"unavailable","reason":"apksigner or Java toolchain not found"}
    with path.open("rb") as stream:
        if hashlib.file_digest(stream,"sha256").hexdigest()!=digest:raise ValueError("APK changed during inspection")
    return {"schema":1,"package":pkg,"apk_sha256":digest,"inventory":archive_review,
            "signature":signature,"controls":manifest_checks(raw),
            "certification":"not_certified","limitations":"No dynamic traffic, authorization, storage, cryptography or exploit assessment. Signature verification is not publisher trust."}
