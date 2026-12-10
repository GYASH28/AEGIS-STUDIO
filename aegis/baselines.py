"""Human-approved, versioned screenshot baselines and recorded comparison outcomes."""
import json
import math
import time
import uuid

class Baselines:
    def __init__(self,store):
        self.store=store
        with store.db() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS visual_baselines(
                    name TEXT NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(name,revision));
                CREATE TABLE IF NOT EXISTS visual_comparisons(
                    id TEXT PRIMARY KEY, payload TEXT NOT NULL);
            """)

    def observation(self,run,step):
        if type(step) is not int or step<0:raise ValueError("Invalid observation step")
        r=self.store.report(run);record=r["run"]
        if record["state"]!="observed" or not r["evidence_integrity"] or r.get("ledger_integrity")!="verified":
            raise ValueError("Requires an observed, integrity-verified run")
        if not record["spec"].get("apk_sha256"):raise ValueError("APK digest required")
        device=next((e["payload"] for e in r["events"] if e["kind"]=="device"),{})
        if not device.get("api") or not device.get("fingerprint"):raise ValueError("Device identity missing")
        matches=[e["payload"] for e in r["events"] if e["kind"]=="observation" and e["payload"].get("step")==step]
        if len(matches)!=1:raise ValueError("Observation not uniquely recorded")
        image=matches[0]["screenshot"];self.store.get(image)
        return {"run":run,"step":step,"package":record["package"],"apk_sha256":record["spec"]["apk_sha256"],
                "device":device,"screenshot":image,"state":matches[0]["state"]}

    def approve(self,name,run,step,threshold,approved):
        if not approved:raise ValueError("Explicit human baseline approval required")
        if not isinstance(name,str) or not 1<=len(name.strip())<=80:raise ValueError("Name required (80 characters maximum)")
        if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not math.isfinite(threshold) or not 0<=threshold<=100:
            raise ValueError("Threshold must be a percentage between 0 and 100")
        name=name.strip();item=self.observation(run,step)
        from .visual import compare_png
        raw=self.store.get(item["screenshot"]);dimensions=compare_png(raw,raw)
        with self.store.db() as c:
            c.execute("BEGIN IMMEDIATE")
            revision=c.execute("SELECT COALESCE(MAX(revision),0)+1 FROM visual_baselines WHERE name=?",(name,)).fetchone()[0]
            item.update(name=name,revision=revision,threshold=threshold,approved_at=time.time(),
                        width=dimensions["width"],height=dimensions["height"])
            c.execute("INSERT INTO visual_baselines VALUES(?,?,?)",(name,revision,json.dumps(item)))
        return item

    def list(self):
        with self.store.db() as c:
            return [json.loads(r[0]) for r in c.execute("SELECT payload FROM visual_baselines ORDER BY name,revision DESC")]

    def compare(self,name,revision,run,step):
        with self.store.db() as c:
            row=c.execute("SELECT payload FROM visual_baselines WHERE name=? AND revision=?",(name,revision)).fetchone()
        if not row:raise ValueError("Unknown baseline revision")
        baseline=json.loads(row[0]);candidate=self.observation(run,step)
        if candidate["package"]!=baseline["package"] or step!=baseline["step"] or any(candidate["device"].get(k)!=baseline["device"].get(k) for k in ("api","fingerprint","model")):
            raise ValueError("Candidate package, observation step or device build differs")
        from .visual import compare_png
        stats=compare_png(self.store.get(baseline["screenshot"]),self.store.get(candidate["screenshot"]),True)
        mask=self.store.put(stats.pop("mask_png"))
        outcome="within_threshold" if stats["changed"]*100<=baseline["threshold"]*stats["pixels"] else "review_required"
        result={"id":uuid.uuid4().hex,"created":time.time(),"baseline":baseline,"candidate":candidate,
                "stats":stats,"mask":mask,"outcome":outcome,
                "scope":"Exact pixel comparison including dynamic content; human review required for semantic/design judgment."}
        with self.store.db() as c:c.execute("INSERT INTO visual_comparisons VALUES(?,?)",(result["id"],json.dumps(result)))
        return result
