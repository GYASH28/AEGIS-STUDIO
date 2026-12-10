"""Host/user-level advisory device lock, independent of workspace path.

This coordinates AEGIS processes only; other ADB clients and OS users are outside scope.
"""
from contextlib import contextmanager
import hashlib
import os
import json
import uuid
from pathlib import Path
from .adb import serial_name

class DeviceBusy(RuntimeError):pass

def lock_root(root=None):
    root=Path(root) if root else Path.home()/".aegis-device-locks"
    root.mkdir(mode=0o700,parents=True,exist_ok=True)
    return root

def recovery_path(serial,root=None):
    return lock_root(root)/(hashlib.sha256(serial_name(serial).encode()).hexdigest()+".recovery.json")

def mark_recovery(serial,checkpoint,journal,root=None):
    path=recovery_path(serial,root)
    temporary=path.with_suffix("."+uuid.uuid4().hex+".tmp")
    try:
        with temporary.open("x",encoding="utf-8") as stream:
            json.dump({"serial":serial,"checkpoint":checkpoint,"journal":str(Path(journal).resolve())},stream)
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:temporary.unlink(missing_ok=True)

def clear_recovery(serial,root=None):
    recovery_path(serial,root).unlink(missing_ok=True)

@contextmanager
def device_lock(serial,root=None,*,allow_recovery=False):
    serial_name(serial)
    root=lock_root(root)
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
        try:
            if not allow_recovery and recovery_path(serial,root).exists():
                raise DeviceBusy("Device quarantined after checkpoint operation; operator reset and recovery acknowledgement required")
            yield
        finally:
            stream.seek(0)
            if os.name=="nt":msvcrt.locking(stream.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(stream.fileno(),fcntl.LOCK_UN)
