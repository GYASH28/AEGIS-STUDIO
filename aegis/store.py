"""Durable run ledger and immutable, digest-addressed evidence."""
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

ZERO_HASH="0"*64

def event_digest(row,previous):
    fields={k:row[k] for k in ("run_id","seq","timestamp","kind","payload")}
    data=json.dumps({"previous":previous,"event":fields},sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest()

def chain_status(events):
    if not events:return "unsealed"
    sealed=[e for e in events if e.get("event_hash")]
    if not sealed:return "unsealed"
    if len(sealed)!=len(events):return "mismatch"
    previous=ZERO_HASH
    for e in events:
        if e.get("previous_hash")!=previous or e.get("event_hash")!=event_digest(e,previous):return "mismatch"
        previous=e["event_hash"]
    return "verified"

TERMINAL = {"observed", "failed", "inconclusive", "cancelled", "interrupted"}

def evidence_refs(events):
    for e in events:
        p=e["payload"]
        if e["kind"]=="observation":
            yield p["screenshot"];yield p["hierarchy"]
        if e["kind"] in ("measurement","finding","verdict","heuristic","diagnostic"):
            for k in ("raw","evidence"):
                if k in p:yield p[k]


class Store:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(mode=0o700,parents=True, exist_ok=True)
        self.blobs = self.root / "blobs"
        self.blobs.mkdir(mode=0o700,exist_ok=True)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS runs(
                id TEXT PRIMARY KEY, serial TEXT NOT NULL, package TEXT NOT NULL,
                state TEXT NOT NULL, spec TEXT NOT NULL, created REAL NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS device_busy ON runs(serial)
                WHERE state = 'running';
            CREATE TABLE IF NOT EXISTS events(
                run_id TEXT NOT NULL REFERENCES runs(id), seq INTEGER NOT NULL,
                timestamp REAL NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY(run_id,seq));
            CREATE TABLE IF NOT EXISTS event_seals(
                run_id TEXT NOT NULL, seq INTEGER NOT NULL, previous_hash TEXT NOT NULL, event_hash TEXT NOT NULL,
                PRIMARY KEY(run_id,seq), FOREIGN KEY(run_id,seq) REFERENCES events(run_id,seq));
            CREATE TABLE IF NOT EXISTS release_exceptions(
                id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
                policy TEXT NOT NULL, apk_sha256 TEXT NOT NULL, gate_id TEXT NOT NULL,
                owner TEXT NOT NULL, reason TEXT NOT NULL, created REAL NOT NULL,
                expires REAL NOT NULL, evidence_hash TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS release_exception_scope
                ON release_exceptions(run_id, policy, apk_sha256);
            CREATE TABLE IF NOT EXISTS rules(
                id TEXT NOT NULL, revision INTEGER NOT NULL, title TEXT NOT NULL,
                body TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL,
                PRIMARY KEY(id,revision));
            """)

    @contextmanager
    def db(self):
        c = sqlite3.connect(self.root / "ledger.sqlite", timeout=10)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA synchronous=FULL")
            with c:
                yield c
        finally:
            c.close()

    def _event(self, c, run, kind, payload):
        seq=c.execute("SELECT COALESCE(MAX(seq),0)+1 FROM events WHERE run_id=?",(run,)).fetchone()[0]
        timestamp=time.time()
        c.execute("INSERT INTO events VALUES(?,?,?,?,?)",(run,seq,timestamp,kind,json.dumps(payload,ensure_ascii=False),))
        previous=c.execute("SELECT event_hash FROM event_seals WHERE run_id=? AND seq=?",(run,seq-1)).fetchone()
        # Legacy unsealed runs remain unsealed; do not retrofit historical trust.
        if seq==1 or previous:
            prior=previous[0] if previous else ZERO_HASH
            row={"run_id":run,"seq":seq,"timestamp":timestamp,"kind":kind,"payload":payload}
            c.execute("INSERT INTO event_seals VALUES(?,?,?,?)",(run,seq,prior,event_digest(row,prior)))

    def start(self, serial, package, spec):
        run = uuid.uuid4().hex
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)",
                      (run,serial,package,"running",json.dumps(spec),time.time()))
            self._event(c,run,"started",spec)
        return run

    def append(self, run, kind, payload):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT state FROM runs WHERE id=?",(run,)).fetchone()
            if not row or row["state"] != "running":
                raise RuntimeError("Run is not active")
            self._event(c,run,kind,payload)

    def finish(self, run, state, reason):
        if state not in TERMINAL:
            raise ValueError("Invalid terminal state")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            updated = c.execute("UPDATE runs SET state=? WHERE id=? AND state='running'",(state,run))
            if updated.rowcount != 1:
                raise RuntimeError("Run already finished or missing")
            self._event(c,run,"finished",{"state":state,"reason":reason})

    def put(self, data):
        digest = hashlib.sha256(data).hexdigest()
        path = self.blobs / digest
        if not path.exists():
            tmp = self.blobs / (digest+"."+uuid.uuid4().hex+".tmp")
            try:
                with tmp.open("xb") as f:
                    f.write(data)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp,path)
            finally:
                tmp.unlink(missing_ok=True)
        self.get(digest)
        return digest

    def get(self, digest, *, max_bytes=None):
        if len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Invalid evidence digest")
        with (self.blobs / digest).open("rb") as stream:
            data = stream.read() if max_bytes is None else stream.read(max_bytes + 1)
        if max_bytes is not None and len(data) > max_bytes:
            raise ValueError("Evidence exceeds the preview byte limit")
        if hashlib.sha256(data).hexdigest()!=digest:
            raise ValueError("Evidence integrity check failed")
        return data

    def runs(self):
        with self.db() as c:
            return [dict(r) for r in c.execute("SELECT * FROM runs ORDER BY created DESC")]

    def _events(self,c,run):
        result=[dict(r) for r in c.execute("""SELECT e.*,s.previous_hash,s.event_hash FROM events e
                LEFT JOIN event_seals s ON s.run_id=e.run_id AND s.seq=e.seq
                WHERE e.run_id=? ORDER BY e.seq""",(run,))]
        for row in result:row["payload"]=json.loads(row["payload"])
        return result

    def events(self,run):
        with self.db() as c:return self._events(c,run)

    def report(self,run):
        with self.db() as c:
            c.execute("BEGIN")
            row=c.execute("SELECT * FROM runs WHERE id=?",(run,)).fetchone()
            if not row:raise ValueError("Unknown run")
            item=dict(row);events=self._events(c,run)
        item["spec"]=json.loads(item["spec"])
        integrity = True
        try:
            for digest in set(evidence_refs(events)):self.get(digest)
        except (OSError,ValueError,KeyError,TypeError):
            integrity=False
        return {"schema":1,"run":item,"events":events,"evidence_integrity":integrity,
                "ledger_integrity":chain_status(events),
                "release_gate":"not_certified","reason":"Exploration is not comprehensive release verification"}

    def save_rule(self,title,body):
        if not 1<=len(title.strip())<=100 or not 1<=len(body.strip())<=5000:
            raise ValueError("Rule title and body are required (100 / 5000 characters maximum)")
        rid=uuid.uuid4().hex
        with self.db() as c:
            c.execute("INSERT INTO rules VALUES(?,?,?,?,?,?)",(rid,1,title.strip(),body.strip(),"draft",time.time()))
        return rid

    def rules(self):
        with self.db() as c:
            return [dict(row) for row in c.execute("""SELECT r.* FROM rules r
                WHERE r.revision=(SELECT MAX(v.revision) FROM rules v WHERE v.id=r.id)
                ORDER BY created DESC""")]

    def review_rule(self,rid):
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM rules WHERE id=? ORDER BY revision DESC LIMIT 1",(rid,)).fetchone()
            if not row or row["status"]!="draft":
                raise ValueError("No draft rule to review")
            c.execute("INSERT INTO rules VALUES(?,?,?,?,?,?)",(rid,row["revision"]+1,row["title"],row["body"],"reviewed",time.time()))
