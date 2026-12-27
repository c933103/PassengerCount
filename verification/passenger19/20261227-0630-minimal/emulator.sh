#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode="${1:?}"
out="$PWD/evidence/$mode"; mkdir -p "$out"
sdk="${ANDROID_HOME:?}"
export PATH="$sdk/platform-tools:$sdk/emulator:$PATH"
export ANDROID_AVD_HOME="$RUNNER_TEMP/pc-diagnostic-avd"
mkdir -p "$ANDROID_AVD_HOME"
tools="$sdk/cmdline-tools/22.0/bin"
"$sdk/cmdline-tools/latest/bin/sdkmanager" --install "cmdline-tools;22.0"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*22\.0(\.0)?$' "$sdk/cmdline-tools/22.0/source.properties"
image="system-images;android-35;google_apis_playstore;x86_64"
"$tools/sdkmanager" --install "$image" > "$out/image-install.txt" 2>&1
cp "$sdk/system-images/android-35/google_apis_playstore/x86_64/source.properties" "$out/image.properties"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*9(\.0)?$' "$out/image.properties"
printf 'no\n' | "$tools/avdmanager" create avd -n fgs-minimal -k "$image" --force > "$out/avd-create.txt" 2>&1
emulator -accel-check > "$out/accel.txt"
# Start the stock host ADB server before launching the fresh emulator. Its ordinary
# host key must exist when the emulator collects its boot authorization properties.
# No guest authorization settings or keys are changed; the runner is disposable.
install -d -m 0700 "$HOME/.android"
adb start-server > "$out/adb-start.txt" 2>&1
test -s "$HOME/.android/adbkey"
test -s "$HOME/.android/adbkey.pub"
printf "Host ADB key and public counterpart present before emulator launch\n" >> "$out/adb-start.txt"
emulator -avd fgs-minimal -no-window -no-audio -no-boot-anim -no-snapshot -wipe-data -memory 4096 -gpu swiftshader -partition-size 8192 -accel on > "$out/emulator.txt" 2>&1 &
ep=$!
trap 'adb emu kill >/dev/null 2>&1 || true; kill "$ep" 2>/dev/null || true; wait "$ep" 2>/dev/null || true' EXIT
timeout 240s adb wait-for-device
deadline=$((SECONDS+340))
until [[ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]]; do
  (( SECONDS < deadline )); kill -0 "$ep"; sleep 2
done
old=""; stable=0
for i in {1..90}; do
  ss="$(adb shell pidof system_server | tr -d '\r')"
  sf="$(adb shell pidof surfaceflinger | tr -d '\r')"
  pair="$ss/$sf"
  if [[ -n "$ss" && -n "$sf" && "$old" == "$pair" ]]; then stable=$((stable+1)); else stable=0; fi
  printf '%s %s %s\n' "$(date -u +%FT%TZ)" "$pair" "$stable" >> "$out/guest-stability.txt"
  old="$pair"
  ((stable>=30)) && break
  sleep 1
done
((stable>=30))
adb shell input keyevent 82
bash run.sh "$mode"
