"""Host/user-level advisory device lock, independent of workspace path.

This coordinates AEGIS processes only; other ADB clients and OS users are outside scope.
"""
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
from .adb import serial_name

class DeviceBusy(RuntimeError):pass

@contextmanager
def device_lock(serial,root=None):
    serial_name(serial)
    root=Path(root) if root else Path.home()/".aegis-device-locks"
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=root/(hashlib.sha256(serial.encode()).hexdigest()+".lock")
    # Never unlink a lock file: another process may still hold an open inode.
    with path.open("a+b") as stream:
        if path.stat().st_size==0:stream.write(b"\0");stream.flush()
        stream.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:raise DeviceBusy("Device is owned by another AEGIS process") from exc
        try:yield
        finally:
            stream.seek(0)
            if os.name=="nt":msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
