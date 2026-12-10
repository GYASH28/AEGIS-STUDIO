"""Narrow, typed Android bridge. No user-supplied shell commands."""
from dataclasses import dataclass
from pathlib import Path
import os
import re
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET

PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
SERIAL = re.compile(r"[A-Za-z0-9_.:-]+")
PNG = b"\x89PNG\r\n\x1a\n"
CHECKPOINT_NAME = re.compile(r"aegis_[0-9a-f]{32}")

class BridgeError(RuntimeError):
    pass

def sdk_tool(name):
    suffix = ".exe" if os.name == "nt" else ""
    roots = [os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
             str(Path.home() / "Android" / "Sdk"), str(Path.home() / "Library" / "Android" / "sdk")]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(str(Path(os.environ["LOCALAPPDATA"]) / "Android" / "Sdk"))
    for root in filter(None, roots):
        base = Path(root)
        candidates = [base / "platform-tools" / (name + suffix),base / "emulator" / (name + suffix)]
        candidates += sorted(base.glob("build-tools/*/" + name + suffix), reverse=True)
        for candidate in candidates:
            if candidate.is_file():
                return str(candidate)
    return shutil.which(name)

def package_name(value):
    if not isinstance(value, str) or not PACKAGE.fullmatch(value):
        raise ValueError("Expected an Android package ID, e.g. com.example.app")
    return value

def serial_name(value):
    if not isinstance(value, str) or not SERIAL.fullmatch(value) or value.startswith("-"):
        raise ValueError("Invalid device serial")
    return value

@dataclass(frozen=True)
class Device:
    serial: str
    state: str
    detail: str

def parse_devices(output):
    devices = []
    for line in output.splitlines():
        parts = line.split(maxsplit=2)
        if len(parts) >= 2 and SERIAL.fullmatch(parts[0]) and parts[1] in (
            "device", "offline", "unauthorized", "recovery", "bootloader", "sideload"
        ):
            devices.append(Device(parts[0], parts[1], parts[2] if len(parts) == 3 else ""))
    return devices

class Bridge:
    def __init__(self, executable=None, invoke=subprocess.run):
        self.exe = executable or sdk_tool("adb")
        self.invoke = invoke

    def _run(self, args, timeout=30, binary=False):
        if not self.exe:
            raise BridgeError("ADB not found. Install Android SDK Platform-Tools.")
        try:
            p = self.invoke([self.exe, *args], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, timeout=timeout, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BridgeError(str(exc)) from exc
        if p.returncode:
            raise BridgeError(p.stderr.decode("utf-8", "replace")[:1500] or
                              p.stdout.decode("utf-8", "replace")[:1500] or "ADB command failed")
        return p.stdout if binary else p.stdout.decode("utf-8", "replace")

    def devices(self, *, timeout=30):
        return parse_devices(self._run(["devices", "-l"], timeout=timeout))

    def device(self, serial, args, timeout=30, binary=False):
        return self._run(["-s", serial_name(serial), *args], timeout, binary)

    def ready(self, serial, *, timeout=30):
        if not any(d.serial == serial and d.state == "device" for d in self.devices(timeout=timeout)):
            raise BridgeError("Device is not authorized and online")
        if self.device(serial, ["shell", "getprop", "sys.boot_completed"], timeout=timeout).strip() != "1":
            raise BridgeError("Device is not fully booted")

    def identity(self, serial, *, timeout=30):
        return {k: self.device(serial, ["shell", "getprop", prop], timeout=timeout).strip()
                for k, prop in {"model":"ro.product.model", "api":"ro.build.version.sdk",
                                "fingerprint":"ro.build.fingerprint"}.items()}

    def installed(self, serial, package, *, timeout=30):
        result = self.device(serial, ["shell", "pm", "list", "packages", package_name(package)], timeout=timeout)
        if any(not line.startswith("package:") for line in result.splitlines() if line.strip()):
            raise BridgeError("Package manager returned an unexpected package list")
        return "package:" + package in result.splitlines()

    def avd_name(self, serial, *, timeout=10):
        if not re.fullmatch(r"emulator-\d+", serial_name(serial)):
            raise ValueError("AVD identity requires an emulator serial")
        lines = self.device(serial, ["emu", "avd", "name"], timeout=timeout).splitlines()
        if len(lines) != 2 or lines[1] != "OK" or not lines[0] or lines[0].startswith("KO:"):
            raise BridgeError("Emulator console did not confirm AVD identity")
        return lines[0]

    def reconnect_emulator(self, serial, *, timeout=5):
        if not re.fullmatch(r"emulator-\d+", serial_name(serial)):
            raise ValueError("Reconnect requires an emulator serial")
        # Host-side reconnect for this transport only. The 'offline' argument
        # would reset every offline or unauthorized device on the ADB server.
        self.device(serial, ["reconnect"], timeout=timeout)

    def checkpoint_marker(self, serial, checkpoint, *, create=False, timeout=5):
        if not CHECKPOINT_NAME.fullmatch(checkpoint) or not re.fullmatch(r"emulator-\d+", serial_name(serial)):
            raise ValueError("Invalid checkpoint marker")
        directory = "/data/local/tmp"
        marker = checkpoint + ".restore-guard"
        path = f"{directory}/{marker}"
        if create:
            self.device(serial, ["shell", "touch", path], timeout=timeout)
        result = self.device(serial, ["shell", "find", directory, "-maxdepth", "1", "-name", marker, "-print"],
                             timeout=timeout).strip()
        if result not in ("", path):
            raise BridgeError("Unexpected checkpoint marker response")
        return result == path

    def install(self, serial, path, package):
        # Explicit fresh install only; never silently replace or clear existing data.
        if self.installed(serial, package):
            raise BridgeError("Package already installed; fresh install refused")
        result = self.device(serial, ["install", str(Path(path).resolve())], timeout=180)
        if "Success" not in result.splitlines():
            raise BridgeError("Installation not confirmed: " + result[:500])
        if not self.installed(serial, package):
            raise BridgeError("Expected package missing after install")
        return result

    def launch(self, serial, package):
        result = self.device(serial, ["shell", "monkey", "-p", package_name(package),
                                      "-c", "android.intent.category.LAUNCHER", "1"])
        if "Events injected: 1" not in result:
            raise BridgeError("Launcher invocation not confirmed: " + result[:500])
        return result

    def lifecycle(self, serial, package, scenario):
        if not serial_name(serial).startswith("emulator-"):
            raise BridgeError("Lifecycle interruption requires dedicated emulator")
        package_name(package)
        if self.foreground(serial)!=package:
            raise BridgeError("Target foreground not confirmed before interruption")
        if scenario=="background_resume":
            self.device(serial,["shell","input","keyevent","KEYCODE_HOME"])
        elif scenario=="process_restart":
            self.device(serial,["shell","am","force-stop",package])
        else:
            raise ValueError("Unsupported lifecycle interruption")
        self.launch(serial,package)

    def screenshot(self, serial):
        data = self.device(serial, ["exec-out", "screencap", "-p"], binary=True)
        if not data.startswith(PNG) or len(data) < 32:
            raise BridgeError("Invalid screenshot data")
        return data

    def hierarchy(self, serial):
        remote = "/data/local/tmp/aegis-" + uuid.uuid4().hex + ".xml"
        try:
            self.device(serial, ["shell", "uiautomator", "dump", remote], timeout=45)
            data = self.device(serial, ["exec-out", "cat", remote], binary=True)
            parse_nodes(data)
            return data
        finally:
            try:
                self.device(serial, ["shell", "rm", remote])
            except BridgeError:
                pass

    def tap(self, serial, x, y):
        if type(x) is not int or type(y) is not int or not (0 <= x <= 20000 and 0 <= y <= 20000):
            raise ValueError("Invalid tap coordinates")
        self.device(serial, ["shell", "input", "tap", str(x), str(y)])

    def foreground(self, serial, *, timeout=30):
        # A best-effort observation. Unknown is never interpreted as a match.
        text = self.device(serial, ["shell", "dumpsys", "activity", "activities"], timeout=timeout)
        for line in text.splitlines():
            if "mResumedActivity" in line or "topResumedActivity" in line:
                match = re.search(r"\b([A-Za-z][\w.]*)/[A-Za-z0-9_.$]+", line)
                if match:
                    return match.group(1)
        return None

    def crash_buffer(self, serial, since):
        if not re.fullmatch(r"\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.000", since):
            raise ValueError("Invalid logcat timestamp")
        return self.device(serial, ["shell", "logcat", "-b", "crash", "-d", "-T", "'" + since + "'",
                                    "-v", "threadtime"], timeout=30)

def inspect_apk(path):
    """Read package identity using the SDK; reject unknown or split delivery."""
    path = Path(path).resolve()
    if not path.is_file() or path.suffix.lower() != ".apk":
        raise ValueError("Select a standalone APK")
    if path.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("APK exceeds 512 MiB ingestion limit")
    tool = sdk_tool("aapt")
    if not tool:
        raise BridgeError("Android SDK Build-Tools (aapt) required for APK identity verification")
    try:
        proc = subprocess.run([tool, "dump", "badging", str(path)], capture_output=True,
                              timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise BridgeError("APK inspection failed") from exc
    output = proc.stdout.decode("utf-8", "replace")
    line = next((s for s in output.splitlines() if s.startswith("package:")), "")
    match = re.search(r"\bname='([^']+)'", line)
    if not match or re.search(r"\bsplit='[^']+'", line):
        raise BridgeError("Unsupported APK or split package")
    return package_name(match.group(1))

def parse_nodes(data):
    if len(data) > 8 * 1024 * 1024 or b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise BridgeError("Unsafe or oversized hierarchy")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise BridgeError("Invalid UI hierarchy") from exc
    if root.tag != "hierarchy":
        raise BridgeError("Unexpected hierarchy document")
    return [dict(n.attrib) for n in root.iter("node")]

def actions_for(nodes, package):
    actions = []
    for node in nodes:
        if node.get("package") != package or node.get("clickable") != "true" or node.get("enabled") != "true":
            continue
        # Skip editable controls; no text entry, credentials, or arbitrary commands.
        if "EditText" in node.get("class", "") or node.get("password") == "true":
            continue
        match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds",""))
        if not match:
            continue
        x1,y1,x2,y2 = map(int, match.groups())
        if 0 <= x1 < x2 <= 20000 and 0 <= y1 < y2 <= 20000:
            actions.append(((x1+x2)//2, (y1+y2)//2, node.get("resource-id",""),
                            node.get("text","")[:100], node.get("content-desc","")[:100]))
    return sorted(set(actions))


def doctor():
    return {name: sdk_tool(name) for name in ("adb","aapt","emulator")}
