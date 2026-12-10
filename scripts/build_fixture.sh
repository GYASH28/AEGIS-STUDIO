#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SDK="${ANDROID_HOME:-${ANDROID_SDK_ROOT:?Set ANDROID_HOME}}"
BT="$SDK/build-tools/35.0.0"
JAR="$SDK/platforms/android-35/android.jar"
VARIANT="${1:-clean}"
case "$VARIANT" in clean) OUT="$ROOT/build/fixture";; logic) OUT="$ROOT/build/fixture-logic";; crash) OUT="$ROOT/build/fixture-crash";; *) exit 2;; esac
mkdir -p "$OUT/classes" "$OUT/dex" "$OUT/src" "$OUT/gen"
cp "$ROOT/fixtures/android/MainActivity.java" "$OUT/src/MainActivity.java"
case "$VARIANT" in
  logic) sed -i 's/count++/count+=2/' "$OUT/src/MainActivity.java";;
  crash) sed -i 's/count++;text.setText("AEGIS fixture: "+count);/throw new IllegalStateException("AEGIS seeded crash");/' "$OUT/src/MainActivity.java";;
esac
"$BT/aapt" package -f -m -J "$OUT/gen" -M "$ROOT/fixtures/android/AndroidManifest.xml" -S "$ROOT/fixtures/android/res" -I "$JAR"
javac -source 8 -target 8 -classpath "$JAR" -d "$OUT/classes" "$OUT/src/MainActivity.java" "$OUT/gen/com/aegis/fixture/R.java"
jar cf "$OUT/classes.jar" -C "$OUT/classes" .
"$BT/d8" --lib "$JAR" --output "$OUT/dex" "$OUT/classes.jar"
"$BT/aapt" package -f -M "$ROOT/fixtures/android/AndroidManifest.xml" -S "$ROOT/fixtures/android/res" -I "$JAR" -F "$OUT/unsigned.apk"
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
