"""Candidate-scoped local release evaluation and exception records."""

from collections import defaultdict
from datetime import datetime, timezone
import json
import re
import time
import uuid

from .adb import BridgeError, parse_nodes
from .flows import validate_flow
from .oracle import VERSION, visible_text

POLICY = "aegis-local-release/1"
DIGEST = re.compile(r"[a-f0-9]{64}")
QUALIFICATION = (
    ("regression", "Supported-device regression", "Requires the approved journey suite and device matrix for this APK."),
    ("performance", "Physical performance", "Requires a matched workload and physical-device frame measurements."),
    ("accessibility", "Accessibility", "Requires independent accessibility results and manual coverage."),
    ("security", "Security and privacy", "Requires review of the required security and privacy controls."),
)


def gate(key, title, state, detail, sequences=()):
    return {"id": key, "title": title, "state": state, "detail": detail, "sequences": list(sequences)}


def _bind_run(report):
    run, events = report["run"], report["events"]
    return (bool(events) and report["ledger_integrity"] == "verified"
            and all(event["seq"] == i and event["run_id"] == run["id"]
                    for i, event in enumerate(events, 1))
            and events[0]["kind"] == "started" and events[0]["payload"] == run["spec"]
            and run["spec"].get("package") == run["package"] and run["spec"].get("serial") == run["serial"]
            and ((run["state"] == "running" and events[-1]["kind"] != "finished")
                 or (events[-1]["kind"] == "finished" and events[-1]["payload"].get("state") == run["state"])))


def _contracts(store, spec, events, run_complete):
    authored = spec.get("flow")
    expected = {}
    if authored is not None:
        try:
            validate_flow(authored)
        except ValueError:
            return gate("contracts", "Recorded contracts", "unverified", "The run contains an invalid authored contract.")
        if authored["initial_text"] is not None:
            expected[0] = authored["initial_text"]
        expected.update({i: step["expect_text"] for i, step in enumerate(authored["steps"], 1)})
    elif spec.get("expected_text"):
        expected[spec["steps"]] = spec["expected_text"]
    if not expected:
        return gate("contracts", "Recorded contracts", "unverified", "The run has no planned exact-text assertions.")

    observations = {}
    verdicts = defaultdict(list)
    for event in events:
        payload = event["payload"]
        step = payload.get("step")
        if type(step) is not int:
            continue
        if event["kind"] == "observation":
            observations[step] = (event["seq"], payload.get("hierarchy"))
        if event["kind"] == "verdict":
            verdicts[step].append(event)

    passed = []
    failed = []
    for step, text in expected.items():
        candidates = verdicts.get(step, [])
        if len(candidates) != 1 or step not in observations:
            continue
        verdict = candidates[0]
        data = verdict["payload"]
        sequence, digest = observations[step]
        if (sequence >= verdict["seq"] or not isinstance(digest, str) or data.get("evidence") != digest
                or data.get("expected") != text or data.get("oracle") != VERSION):
            continue
        try:
            nodes = parse_nodes(store.get(digest, max_bytes=8 * 1024 * 1024))
            outcome = visible_text(nodes, spec["package"], text)["outcome"]
        except (OSError, TypeError, ValueError, BridgeError):
            continue
        if outcome == data.get("outcome") == "pass":
            passed.append(verdict["seq"])
        if outcome == data.get("outcome") == "fail":
            failed.append(verdict["seq"])
    detail = f"{len(passed)} of {len(expected)} planned assertions passed with linked hierarchy evidence."
    if failed:
        return gate("contracts", "Recorded contracts", "failed", detail, (*passed, *failed))
    state = "verified" if run_complete and len(passed) == len(expected) else "unverified"
    return gate("contracts", "Recorded contracts", state, detail, passed)


def evaluate(store, run_id=None, *, now=None):
    """Evaluate the selected run without changing any ledger or gate evidence."""
    now = time.time() if now is None else now
    result = {"schema": 1, "policy": POLICY, "evaluated_at": now, "candidate": None, "gates": [], "exceptions": []}
    rows = result["gates"]
    if run_id:
        report = store.report(run_id)
        run, events = report["run"], report["events"]
        spec = run["spec"]
        digest = spec.get("apk_sha256")
        digest = digest if isinstance(digest, str) and DIGEST.fullmatch(digest) else None
        bound = _bind_run(report)
        intact = bound and report["evidence_integrity"]
        done = run["state"] in ("observed", "failed") and intact
        device = next((e["payload"] for e in events if e["kind"] == "device"), {}) if bound else {}
        result["candidate"] = {"run": run_id, "package": run["package"], "apk_sha256": digest,
                               "state": run["state"], "device": run["serial"], "api": device.get("api"),
                               "ledger_integrity": report["ledger_integrity"],
                               "evidence_integrity": report["evidence_integrity"]}
        if not report["evidence_integrity"] or (report["ledger_integrity"] == "verified" and not bound) or report["ledger_integrity"] == "mismatch":
            rows.append(gate("integrity", "Candidate integrity", "failed", "The run identity, ledger or its stored evidence failed verification."))
        elif not done or not digest:
            rows.append(gate("integrity", "Candidate integrity", "unverified", "Requires a completed, sealed run bound to an APK digest."))
        else:
            rows.append(gate("integrity", "Candidate integrity", "verified", "APK identity is bound to the completed, sealed run and its evidence.", (1, events[-1]["seq"])))

        findings = [event["seq"] for event in events if intact and
                    ((event["kind"] == "finding" and str(event["payload"].get("severity")).lower() == "critical")
                     or (event["kind"] == "verdict" and event["payload"].get("outcome") == "fail"))]
        if findings or (bound and run["state"] == "failed"):
            rows.append(gate("failures", "Confirmed failures", "failed", "The selected run records a failure.", findings or (events[-1]["seq"],)))
        elif done and any(e["kind"] == "observation" for e in events):
            rows.append(gate("failures", "Confirmed failures", "verified", "No critical finding or failed assertion was recorded within this run.", (events[-1]["seq"],)))
        else:
            rows.append(gate("failures", "Confirmed failures", "unverified", "Requires completed, integrity-checked application observations."))
        if intact and digest:
            rows.append(_contracts(store, spec, events, run["state"] == "observed"))
        else:
            rows.append(gate("contracts", "Recorded contracts", "unverified", "Requires verified hierarchy evidence bound to the candidate APK."))
        if intact and digest:
            with store.db() as connection:
                exceptions = connection.execute(
                    """SELECT * FROM release_exceptions
                       WHERE run_id=? AND policy=? AND apk_sha256=? AND evidence_hash=?
                       ORDER BY created DESC,id DESC""",
                    (run_id, POLICY, digest, events[-1]["event_hash"]),
                )
                result["exceptions"] = [{**dict(row), "status": "active" if row["expires"] > now else "expired"}
                                        for row in exceptions]
    else:
        for key, title in (("integrity", "Candidate integrity"), ("failures", "Confirmed failures"),
                           ("contracts", "Recorded contracts")):
            rows.append(gate(key, title, "unverified", "Select a campaign to review candidate evidence."))

    for key, title, detail in QUALIFICATION:
        rows.append(gate(key, title, "unverified", detail))
    result["blockers"] = [row["id"] for row in rows if row["state"] != "verified"]
    result["decision"] = "held" if result["blockers"] else "policy_satisfied"
    return result


def record_exception(store, run_id, gate_id, owner, reason, expires, *, now=None):
    """Record a local exception with a fixed scope. Original gate outcomes remain authoritative."""
    now = time.time() if now is None else now
    if not isinstance(expires, (int, float)) or not now < expires <= now + 366 * 86400:
        raise ValueError("Exception expiry must be within one year and in the future")
    owner, reason = owner.strip(), reason.strip()
    if not 1 <= len(owner) <= 120 or not 1 <= len(reason) <= 2000:
        raise ValueError("Supply an owner and a reason (120 and 2000 characters maximum)")
    review = evaluate(store, run_id, now=now)
    selected = review["candidate"]
    states = {row["id"]: row for row in review["gates"]}
    if gate_id not in states or gate_id == "integrity" or states[gate_id]["state"] == "verified":
        raise ValueError("Choose an unresolved gate other than candidate integrity")
    if states["integrity"]["state"] != "verified":
        raise ValueError("Exceptions require a completed, integrity-checked candidate with an APK digest")
    evidence_hash = store.events(run_id)[-1]["event_hash"]
    identifier = uuid.uuid4().hex
    with store.db() as connection:
        connection.execute("INSERT INTO release_exceptions VALUES(?,?,?,?,?,?,?,?,?,?)",
                           (identifier, run_id, POLICY, selected["apk_sha256"], gate_id, owner, reason,
                            now, expires, evidence_hash))
    return identifier


def timestamp_text(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%d %b %Y, %H:%M UTC")


def export_assessment(assessment, destination):
    payload = json.dumps(assessment, indent=2, ensure_ascii=False) + "\n"
    with open(destination, "x", encoding="utf-8") as output:
        output.write(payload)
