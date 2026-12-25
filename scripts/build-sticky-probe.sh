#!/usr/bin/env bash
set -euo pipefail
[[ ${CI:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || exit 2
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
: "${ANDROID_HOME:?}"
: "${RUNNER_TEMP:?}"
TOOLS="$ANDROID_HOME/build-tools/35.0.0"
PLATFORM="$ANDROID_HOME/platforms/android-35/android.jar"
SRC="$ROOT/tests/sticky-probe"
OUT="$ROOT/android/build/sticky-probe"
mkdir -p "$OUT"
TMP="$(mktemp -d "$RUNNER_TEMP/sticky-probe-build.XXXXXX")"
trap 'rm -rf "$TMP"' EXIT
# One disposable signer for this test only; never export or reuse a production key.
keytool -genkeypair -keystore "$TMP/test.jks" -alias diagnostic -storepass fixtureonly -keypass fixtureonly -keyalg RSA -keysize 2048 -validity 1 -dname 'CN=Disposable sticky probe' > "$OUT/keytool.log" 2>&1
build() {
 local name=$1 manifest=$2; shift 2
 mkdir -p "$TMP/$name/classes" "$TMP/$name/dex"
 "$TOOLS/aapt2" link -o "$TMP/$name/base.apk" -I "$PLATFORM" --manifest "$SRC/$manifest"
 javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$PLATFORM:$TOOLS/core-lambda-stubs.jar" -d "$TMP/$name/classes" "$@"
 find "$TMP/$name/classes" -name '*.class' -print0 | xargs -0 "$TOOLS/d8" --lib "$PLATFORM" --min-api 35 --output "$TMP/$name/dex"
 cp "$TMP/$name/base.apk" "$TMP/$name/unsigned.apk"
 (cd "$TMP/$name/dex" && zip -q "$TMP/$name/unsigned.apk" classes.dex)
 "$TOOLS/zipalign" -f 4 "$TMP/$name/unsigned.apk" "$TMP/$name/aligned.apk"
 "$TOOLS/apksigner" sign --ks "$TMP/test.jks" --ks-key-alias diagnostic --ks-pass pass:fixtureonly --key-pass pass:fixtureonly --out "$OUT/$name.apk" "$TMP/$name/aligned.apk"
 "$TOOLS/apksigner" verify --verbose "$OUT/$name.apk" > "$OUT/$name-verification.txt"
}
build target AndroidManifest.xml "$SRC/ProbeActivity.java" "$SRC/StickyService.java" "$SRC/LocationStickyService.java" "$SRC/DataStickyService.java"
build helper HelperManifest.xml "$SRC/HelperService.java" "$SRC/HelperActivity.java"
(cd "$OUT" && sha256sum target.apk helper.apk > apk-sha256.txt)
