"""Capture actual native Qt workspaces from real emulator-run evidence."""
import os
from pathlib import Path
from aegis.desktop import Studio
from aegis.typography import create_application

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
app=create_application([])
win=Studio(Path("build/android-evidence"))
win.resize(1440,900)
win.show()
out=Path("build/real-ui-verification");out.mkdir(parents=True,exist_ok=True)
assert win.selected_run, "No real campaign available"
for name in win.pages:
    win.go(name)
    app.processEvents()
    assert win.grab().save(str(out/(name.lower().replace(" ","-")+".png")))
win.close()
