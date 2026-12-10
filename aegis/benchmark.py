"""Known-defect benchmark scoring with explicit denominators and unknown outcomes."""
from math import sqrt

def wilson(success,total):
    if not total:return None
    z=1.96;p=success/total;den=1+z*z/total
    centre=(p+z*z/(2*total))/den
    radius=z*sqrt(p*(1-p)/total+z*z/(4*total*total))/den
    return [round(max(0,centre-radius),4),round(min(1,centre+radius),4)]

def evaluate(cases):
    ids=set();tp=fp=tn=fn=unknown=0
    for c in cases:
        if c["id"] in ids or type(c["defective"]) is not bool:raise ValueError("Duplicate or invalid benchmark case")
        ids.add(c["id"])
        outcome=c["outcome"]
        if outcome not in ("detected","not_detected","unknown"):raise ValueError("Unknown outcome")
        if outcome=="unknown":unknown+=1
        elif c["defective"]:
            if outcome=="detected":tp+=1
            else:fn+=1
        else:
            if outcome=="detected":fp+=1
            else:tn+=1
    eligible=sum(c["defective"] for c in cases)
    return {"total":len(cases),"known_defects":eligible,"tp":tp,"fp":fp,"tn":tn,"fn":fn,"unknown":unknown,
            "recall_all_known":tp/eligible if eligible else None,"recall_wilson_95":wilson(tp,eligible),
            "precision_adjudicated":tp/(tp+fp) if tp+fp else None,"precision_wilson_95":wilson(tp,tp+fp),
            "scope":"Small seeded benchmark; no comparison with competing systems or unknown-defect recall."}
