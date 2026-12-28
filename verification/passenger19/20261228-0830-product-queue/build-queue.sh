#!/usr/bin/env bash
set -euo pipefail
[[ ${CI:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || exit 2
root=$(pwd)
src=$root/../diagnostic/verification/passenger19/20261228-0800-restart-queue
tools=$ANDROID_HOME/build-tools/35.0.0
platform=$ANDROID_HOME/platforms/android-35/android.jar
out=$root/android/build/queue-fixture
mkdir -p "$out"
tmp=$(mktemp -d "$RUNNER_TEMP/queue-only-build.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/classes" "$tmp/dex"
keytool -genkeypair -keystore "$tmp/test.jks" -alias fixture -storepass fixtureonly -keypass fixtureonly -keyalg RSA -keysize 2048 -validity 1 -dname 'CN=Disposable queue fixture' > "$out/keytool.log" 2>&1
"$tools/aapt2" link -o "$tmp/base.apk" -I "$platform" --manifest "$src/QueueManifest.xml"
javac -encoding UTF-8 -source 8 -target 8 -bootclasspath "$platform:$tools/core-lambda-stubs.jar" -d "$tmp/classes" "$src/QueueActivity.java" "$src/QueueService.java"
find "$tmp/classes" -name '*.class' -print0 | xargs -0 "$tools/d8" --lib "$platform" --min-api 35 --output "$tmp/dex"
cp "$tmp/base.apk" "$tmp/unsigned.apk"
(cd "$tmp/dex" && zip -q "$tmp/unsigned.apk" classes.dex)
"$tools/zipalign" -f 4 "$tmp/unsigned.apk" "$tmp/aligned.apk"
"$tools/apksigner" sign --ks "$tmp/test.jks" --ks-key-alias fixture --ks-pass pass:fixtureonly --key-pass pass:fixtureonly --out "$out/queue.apk" "$tmp/aligned.apk"
"$tools/apksigner" verify --verbose "$out/queue.apk" > "$out/queue-verification.txt"
(cd "$out" && sha256sum queue.apk > queue.sha256)
