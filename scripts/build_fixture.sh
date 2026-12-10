#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Set ANDROID_HOME}}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-35/android.jar"
OUT="$ROOT/build/fixture"
mkdir -p "$OUT/classes" "$OUT/dex"
javac -source 8 -target 8 -classpath "$JAR" -d "$OUT/classes" "$ROOT/fixtures/android/MainActivity.java"
"$BT/d8" --lib "$JAR" --output "$OUT/dex" "$OUT/classes/com/aegis/fixture/MainActivity.class"
"$BT/aapt" package -f -M "$ROOT/fixtures/android/AndroidManifest.xml" -I "$JAR" -F "$OUT/unsigned.apk"
python - "$OUT" <<'PY'
import sys, zipfile
from pathlib import Path
p=Path(sys.argv[1])
with zipfile.ZipFile(p/"unsigned.apk","a",compression=zipfile.ZIP_DEFLATED) as z:
    z.write(p/"dex/classes.dex","classes.dex")
PY
"$BT/zipalign" -f 4 "$OUT/unsigned.apk" "$OUT/aligned.apk"
if [ ! -f "$OUT/fixture.jks" ]; then
  keytool -genkeypair -keystore "$OUT/fixture.jks" -storepass fixture123 -keypass fixture123 -alias fixture -dname 'CN=AEGIS Test Fixture' -keyalg RSA -keysize 2048 -validity 365
fi
"$BT/apksigner" sign --ks "$OUT/fixture.jks" --ks-pass pass:fixture123 --key-pass pass:fixture123 --out "$OUT/fixture.apk" "$OUT/aligned.apk"
"$BT/apksigner" verify "$OUT/fixture.apk"
