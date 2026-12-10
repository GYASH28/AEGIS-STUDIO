"""Declarative, bounded authored UI contracts; no arbitrary shell or code."""
import json
from pathlib import Path

def valid_text(v):
    return isinstance(v,str) and 1<=len(v)<=256 and bool(v.strip())

def validate_flow(flow):
    if not isinstance(flow,dict) or set(flow)!={"initial_text","steps"}:raise ValueError("Flow requires initial_text and steps")
    if flow["initial_text"] is not None and not valid_text(flow["initial_text"]):raise ValueError("Invalid initial text")
    steps=flow["steps"]
    if not isinstance(steps,list) or not 1<=len(steps)<=25:raise ValueError("Flow needs 1–25 steps")
    for item in steps:
        if not isinstance(item,dict) or set(item)!={"selector","expect_text"}:raise ValueError("Step requires selector and expect_text")
        selector=item["selector"]
        if not isinstance(selector,dict) or len(selector)!=1 or not set(selector)<= {"resource","label"} or not all(valid_text(v) for v in selector.values()):raise ValueError("Choose an exact resource or label selector")
        if not valid_text(item["expect_text"]):raise ValueError("Every step requires explicit expected text")
    return flow

def load_flow(path):
    path=Path(path)
    if path.stat().st_size>65536:raise ValueError("Flow manifest exceeds 64 KiB")
    return validate_flow(json.loads(path.read_text(encoding="utf-8")))

def select_control(candidates,selector):
    key,value=next(iter(selector.items()))
    matches=[a for a in candidates if (a[2] if key=="resource" else a[3] or a[4])==value]
    if len(matches)!=1:raise ValueError("Authored selector must match exactly one eligible control")
    return matches[0]
