#!/usr/bin/env bash
# Builds and boots only a disposable custom AOSP emulator; not an acceptance lane.
set -euo pipefail
BUNDLE="$(cd "$(dirname "$0")" && pwd)"
HEAD=08611419d180dc87f3f7cc5fecc18e5614219459
[[ $# == 3 ]] || { echo "Usage: $0 DISPOSABLE_AOSP_CHECKOUT EXACT_PR_CHECKOUT EMPTY_EVIDENCE_DIR" >&2; exit 2; }
AOSP="$(realpath -e "$1")"; INPUT="$(realpath -e "$2")"; RESULT="$(realpath -e "$3")"
[[ -f "$AOSP/build/envsetup.sh" && -d "$AOSP/.repo" && -z "$(ls -A "$RESULT")" ]] || {
  echo 'Use an isolated AOSP repo checkout and an empty evidence directory'; exit 2;
}
[[ -r /dev/kvm && -w /dev/kvm ]] || { echo 'KVM unavailable: no emulator or build started' | tee "$RESULT/blocked.txt"; exit 2; }
: "${ANDROID_HOME:?Install Android SDK platform-tools, build-tools 35.0.0, emulator, and cmdline-tools}"
: "${RUNNER_TEMP:?Set this to a writable private scratch directory}"
: "${PC19_JOBS:=12}"
[[ "$PC19_JOBS" =~ ^[1-9][0-9]*$ ]] || exit 2
for t in "$ANDROID_HOME/emulator/emulator" "$ANDROID_HOME/platform-tools/adb" "$ANDROID_HOME/build-tools/35.0.0/dexdump" "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"; do
  [[ -x "$t" ]] || { echo "Android SDK tool unavailable: $t"; exit 2; }
done
"$ANDROID_HOME/emulator/emulator" -accel-check > "$RESULT/host-accel.txt" 2>&1
APP="$RESULT/app"
[[ "$(git -C "$INPUT" rev-parse HEAD)" == "$HEAD" ]] || { echo 'Wrong PassengerCount head'; exit 2; }
if ! git -C "$AOSP/frameworks/base" diff --quiet HEAD -- services/core/java/com/android/server/am/ActiveServices.java; then
  echo 'Refusing already modified ActiveServices; use a clean disposable source tree'; exit 2
fi
service="$AOSP/frameworks/base/services/core/java/com/android/server/am/ActiveServices.java"
printf '%s  %s\n' 53c46c8b932221d3d1223c26b9d873b1b718b3d2f80ee2a0114092360a87664d "$service" | sha256sum -c
git -C "$AOSP/frameworks/base" apply --check "$BUNDLE/aosp-api35-r1-first-plan.patch"
(
  cd "$AOSP"
  repo manifest -r > "$RESULT/manifest.xml"
  git -C frameworks/base rev-parse HEAD > "$RESULT/frameworks-base-head.txt"
  git -C frameworks/base apply "$BUNDLE/aosp-api35-r1-first-plan.patch"
  git -C frameworks/base diff --check
  git -C frameworks/base diff > "$RESULT/frameworks-base-applied.patch"
  set +u
  source build/envsetup.sh
  lunch sdk_phone64_x86_64-trunk_staging-userdebug
  [[ "$(get_build_var PLATFORM_SDK_VERSION)" == 35 ]] || { echo "AOSP target is not API 35"; exit 2; }
  m -j"$PC19_JOBS"
  set -u
  [[ "$ANDROID_PRODUCT_OUT" == "$AOSP/"* && -s "$ANDROID_PRODUCT_OUT/system/framework/services.jar" ]]
  [[ -s "$ANDROID_PRODUCT_OUT/system.img" && -s "$ANDROID_PRODUCT_OUT/userdata.img" ]]
  sha256sum "$ANDROID_PRODUCT_OUT/system.img" "$ANDROID_PRODUCT_OUT/userdata.img" \
             "$ANDROID_PRODUCT_OUT/system/framework/services.jar" > "$RESULT/custom-images.sha256"
  export PC19_SERVICES_SHA256="$(sha256sum "$ANDROID_PRODUCT_OUT/system/framework/services.jar" | awk '{print $1}')"
  git clone --quiet --no-hardlinks --no-checkout --local "$INPUT" "$APP"
  git -C "$APP" checkout --quiet --detach "$HEAD"
  # Same original app/test build entry points as CI. Never reuse a stale APK.
  (
    umask 077
    key_dir="$(mktemp -d "$RUNNER_TEMP/pc19-validation.XXXXXXXX")"
    export SIGNING_KEYSTORE="$key_dir/validation.p12"
    export SIGNING_STORE_PASSWORD=validation123 SIGNING_KEY_PASSWORD=validation123 SIGNING_KEY_ALIAS=passengercount
    trap 'rm -rf "$key_dir"' EXIT
    keytool -genkeypair -keystore "$SIGNING_KEYSTORE" -storepass "$SIGNING_STORE_PASSWORD" \
      -keypass "$SIGNING_KEY_PASSWORD" -alias "$SIGNING_KEY_ALIAS" -keyalg RSA -keysize 2048 \
      -validity 30 -dname "CN=PassengerCount ephemeral diagnostic only"
    bash "$APP/android/build.sh"
    bash "$APP/scripts/build-android-tests.sh"
  )
  sha256sum "$APP/android/build/PassengerCount.apk" "$APP/android/build/lifecycle-tests/PassengerCount-lifecycle-tests.apk" > "$RESULT/diagnostic-apk.sha256"
  python3 "$BUNDLE/make-diagnostic-harness.py" "$APP/scripts/test-android-installed.sh" > "$APP/scripts/test-android-installed-custom.sh"
  bash -n "$APP/scripts/test-android-installed-custom.sh"
  for control in 0 1; do
    rc=0
    CI=true PASSENGER_RESTART_RACE=1 PASSENGER_RESTART_RACE_ONLY=1 PASSENGER_RESTART_NO_TRIGGER="$control" \
      timeout --kill-after=5s 8m bash "$APP/scripts/test-android-installed-custom.sh" > "$RESULT/harness-$control.log" 2>&1 || rc=$?
    printf '%s\n' "$rc" > "$RESULT/harness-$control-exit-code.txt"
  done
  python3 "$BUNDLE/decode-harness-logs.py" "$APP/android/build/custom-aosp-api35-diagnostic-evidence" > "$RESULT/first-plan.json"
) 2>&1 | tee "$RESULT/runner.log"
