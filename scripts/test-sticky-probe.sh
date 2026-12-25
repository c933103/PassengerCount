#!/usr/bin/env bash
set -euo pipefail
[[ ${CI:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || { echo 'Refusing non-hosted device'; exit 2; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
: "${ANDROID_HOME:?}"
: "${RUNNER_TEMP:?}"
API=${1:?}
KIND=${2:?}
case "$API" in 35|36) ;; *) exit 2;; esac
case "$KIND" in location|dataSync) ;; *) exit 2;; esac
OUT="$ROOT/android/build/sticky-probe/evidence"
mkdir -p "$OUT"
SDKMANAGER="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
AVDMANAGER="$ANDROID_HOME/cmdline-tools/latest/bin/avdmanager"
ADB="$ANDROID_HOME/platform-tools/adb"
EMULATOR="$ANDROID_HOME/emulator/emulator"
IMAGE="system-images;android-$API;google_apis;x86_64"
SERIAL=emulator-5556
TEMP="$(mktemp -d "$RUNNER_TEMP/sticky-probe-device.XXXXXX")"
export ANDROID_AVD_HOME="$TEMP/avds"
mkdir -p "$ANDROID_AVD_HOME"
NAME="sticky_probe_${GITHUB_RUN_ID:-ci}_${GITHUB_RUN_ATTEMPT:-1}"
EMU_PID=
adb() { "$ADB" -s "$SERIAL" "$@"; }
cleanup() {
 local rc=$?
 printf '%s\n' "$rc" > "$OUT/exit-code.txt"
 if [[ -n "$EMU_PID" ]]; then
  adb logcat -d -v threadtime > "$OUT/final-logcat.txt" 2>&1 || true
  adb emu kill >/dev/null 2>&1 || true
  wait "$EMU_PID" 2>/dev/null || true
 fi
}
trap cleanup EXIT
git -C "$ROOT" rev-parse HEAD HEAD^{tree} > "$OUT/source.txt"
git -C "$ROOT" ls-tree -r HEAD -- tests/sticky-probe scripts/build-sticky-probe.sh scripts/test-sticky-probe.sh scripts/run-sticky-probe.py > "$OUT/fixture-paths.txt"
cp "$ROOT/android/build/sticky-probe/apk-sha256.txt" "$OUT/"
cp "$ROOT/android/build/sticky-probe/"*-verification.txt "$OUT/"
(cd "$ROOT/android/build/sticky-probe" && sha256sum -c apk-sha256.txt)
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo 'KVM access missing'; exit 2; }
image_ready=false
for attempt in 1 2 3; do
 if "$SDKMANAGER" emulator "$IMAGE" > "$OUT/sdk-image-$attempt.txt" 2>&1 && [[ -s "$ANDROID_HOME/system-images/android-$API/google_apis/x86_64/system.img" ]]; then image_ready=true;break;fi
 if ((attempt<3)); then sleep "$((attempt*5))";fi
done
$image_ready || { echo 'Requested stock image unavailable';exit 2; }
"$SDKMANAGER" --list_installed > "$OUT/sdk-installed.txt"
"$EMULATOR" -version > "$OUT/emulator-version.txt" 2>&1
"$EMULATOR" -accel-check > "$OUT/acceleration.txt" 2>&1
"$ADB" start-server
if "$ADB" devices | grep -q "^$SERIAL[[:space:]]"; then echo 'Serial already exists; refusing';exit 2;fi
printf 'no\n' | "$AVDMANAGER" create avd -n "$NAME" -k "$IMAGE" -p "$TEMP/device" > "$OUT/avd-create.txt" 2>&1
"$EMULATOR" -avd "$NAME" -port 5556 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -accel on > "$OUT/emulator.txt" 2>&1 &
EMU_PID=$!
booted=false
for ((i=0;i<180;i++)); do
 if [[ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]]; then booted=true;break;fi
 kill -0 "$EMU_PID" 2>/dev/null || break
 sleep 1
done
$booted || { echo 'Boot incomplete';exit 2; }
[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" == "$API" ]]
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 ]]
adb shell getprop ro.build.fingerprint > "$OUT/device-fingerprint.txt"
adb shell getprop ro.build.type > "$OUT/device-build-type.txt"
adb shell getprop ro.build.version.sdk > "$OUT/device-api.txt"
for pkg in app.passengercount.stickyprobe app.passengercount.stickyhelper app.passengercount; do
 if adb shell pm path "$pkg" | grep -q '^package:'; then echo 'Existing target, helper or production app; refusing';exit 2;fi
done
adb install "$ROOT/android/build/sticky-probe/target.apk" > "$OUT/install-target.txt"
adb install "$ROOT/android/build/sticky-probe/helper.apk" > "$OUT/install-helper.txt"
python3 "$ROOT/scripts/run-sticky-probe.py" --adb "$ADB" --serial "$SERIAL" --out "$OUT" --kind "$KIND"
