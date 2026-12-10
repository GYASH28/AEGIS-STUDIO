"""Capture the native Qt workspaces using the recorded Android fixture ledger."""

import os
from pathlib import Path

from aegis.desktop import Studio
from aegis.typography import create_application


os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
app = create_application([])
win = Studio(Path("build/android-evidence"))
win.resize(1440, 900)
win.show()
out = Path("build/real-ui-verification")
out.mkdir(parents=True, exist_ok=True)
assert win.selected_run, "No real campaign available"
failed_run = next((run for run in win.store.runs() if run["state"] == "failed" and any(
    event["kind"] == "finding" and event["payload"].get("evidence")
    for event in win.store.events(run["id"])
)), None)
assert failed_run, "No real fixture failure with linked evidence"
win.global_run.setCurrentIndex(win.global_run.findData(failed_run["id"]))
for name in win.pages:
    win.go(name)
    app.processEvents()
    if name == "Evidence Theater":
        assert win.capture_pool.waitForDone(10_000), "Capture decoding timed out"
        app.processEvents()
        assert win.shot.original is not None, win.shot.text()
    assert win.grab().save(str(out / (name.lower().replace(" ", "-") + ".png")))
win.close()
