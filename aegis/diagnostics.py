"""Read-only Android diagnostics. Observations, not compliance verdicts."""
import csv
import math
import re
import statistics
import xml.etree.ElementTree as ET
from .adb import parse_nodes, package_name

MAX_RAW=2*1024*1024
MAX_FRAMES=600
MAX_HINTS=200

def parse_framestats(raw):
    frames=[];header=None;in_profile=False;excluded=0
    for line in raw.splitlines():
        line=line.strip()
        if line=="---PROFILEDATA---":
            in_profile=not in_profile;header=None;continue
        if not in_profile or not line:continue
        row=next(csv.reader([line]))
        if "Flags" in row and "IntendedVsync" in row and "FrameCompleted" in row:
            header=row;continue
        if not header:continue
        values=dict(zip(header,row))
        try:
            flags=int(values["Flags"]);start=int(values["IntendedVsync"]);end=int(values["FrameCompleted"])
            if flags or not 0<start<end<2**63-1 or end-start>10_000_000_000:
                excluded+=1;continue
            deadline=int(values.get("FrameDeadline","0") or 0)
        except (ValueError,KeyError):
            excluded+=1;continue
        frames.append({"ms":round((end-start)/1e6,3),
                       "deadline_missed":end>deadline if start<deadline<2**63-1 else None})
    total=len(frames);frames=frames[-MAX_FRAMES:]
    ordered=sorted(x["ms"] for x in frames)
    known=[x for x in frames if x["deadline_missed"] is not None]
    return {"status":"observed" if frames else "unavailable","frames":frames,"eligible_count":total,
            "sampled_count":len(frames),"excluded_rows":excluded,
            "p50_ms":round(statistics.median(ordered),3) if ordered else None,
            "p95_ms":ordered[math.ceil(.95*len(ordered))-1] if ordered else None,
            "known_deadlines":len(known),"missed_deadlines":sum(x["deadline_missed"] for x in known),
            "scope":"HWUI frame history; not presentation FPS or physical-device certification"}

def parse_meminfo(raw):
    match=re.search(r"TOTAL PSS:\s*([\d,]+)",raw)
    if not match:match=re.search(r"(?m)^\s*TOTAL\s+([\d,]+)\s+\d",raw)
    return {"status":"observed" if match else "unavailable",
            "pss_kib":int(match.group(1).replace(",","")) if match else None,
            "scope":"Point-in-time proportional set size; not a leak assessment"}

def parse_density(raw):
    matches=re.findall(r"(?:Override|Physical) density:\s*(\d+)",raw)
    value=int(matches[-1]) if matches else None
    return value if value and 40<=value<=1200 else None

def accessibility_hints(xml,package,density=None):
    parse_nodes(xml);root=ET.fromstring(xml);hints=[]
    for node in root.iter("node"):
        a=node.attrib
        if a.get("package")!=package or a.get("clickable")!="true" or a.get("enabled")!="true":
            continue
        identity={"resource":a.get("resource-id",""),"class":a.get("class",""),"bounds":a.get("bounds","")}
        if not any(n.get("text","").strip() or n.get("content-desc","").strip() for n in node.iter("node")):
            hints.append({**identity,"rule":"possible_missing_accessible_label","detail":"No label visible on node or descendants"})
        m=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",a.get("bounds",""))
        if m and density:
            x1,y1,x2,y2=map(int,m.groups())
            w,h=(x2-x1)*160/density,(y2-y1)*160/density
            if 0<min(w,h)<48:
                hints.append({**identity,"rule":"possible_small_target","detail":f"Observed bounds {w:.1f} × {h:.1f} dp; actual touch area may differ"})
        if len(hints)>=MAX_HINTS:break
    return hints[:MAX_HINTS]

def collect(bridge,serial,package,store,event):
    package_name(package)
    for kind,command,parse in [
        ("frame_stats",["shell","dumpsys","gfxinfo",package,"framestats"],parse_framestats),
        ("memory",["shell","dumpsys","meminfo",package],parse_meminfo)
    ]:
        try:
            raw=bridge.device(serial,command,timeout=30)
            data=raw.encode("utf-8")
            if len(data)>MAX_RAW:raise ValueError("Diagnostic output exceeds budget")
            result=parse(raw);result["raw"]=store.put(data)
        except Exception as exc:
            result={"status":"unavailable","reason":str(exc)[:500]}
        event("measurement",{"kind":kind,**result})
