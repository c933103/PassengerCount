#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mode="${1:?new-entry|preseed}"
[[ "$mode" == new-entry || "$mode" == preseed ]]
T=app.pcdiagnostic.target
H=app.pcdiagnostic.helper
out="$PWD/evidence/$mode"
mkdir -p "$out"
date -u +%FT%TZ > "$out/begin.txt"
(cd apks; sha256sum -c SHA256SUMS; cp SHA256SUMS "$out/apks.sha256")
adb shell getprop ro.build.fingerprint | tr -d '\r' > "$out/fingerprint.txt"
adb shell getprop ro.build.version.sdk | tr -d '\r' > "$out/sdk.txt"
grep -qx 35 "$out/sdk.txt"
grep -Fxq 'google/sdk_gphone64_x86_64/emu64xa:15/AE3A.240806.036/12592187:user/release-keys' "$out/fingerprint.txt"
adb shell getconf PAGE_SIZE | tr -d '\r' > "$out/pagesize.txt"
grep -qx 4096 "$out/pagesize.txt"
adb install apks/target.apk > "$out/target-install.txt"
adb install apks/helper.apk > "$out/helper-install.txt"
adb shell pm grant "$T" android.permission.ACCESS_COARSE_LOCATION
adb shell pm grant "$T" android.permission.ACCESS_FINE_LOCATION
adb shell dumpsys package "$T" > "$out/target-package.txt"
adb logcat -v threadtime > "$out/logcat.txt" &
lp=$!
trap 'kill "$lp" 2>/dev/null || true; wait "$lp" 2>/dev/null || true' EXIT
timeout 12s adb shell am start -W -n "$H/.Warm" > "$out/helper-warm.txt"
for i in {1..50}; do grep -q "PCMinimalHelper.*WARM pid=" "$out/logcat.txt" && break; sleep .1; done
grep -q "PCMinimalHelper.*WARM pid=" "$out/logcat.txt"
timeout 12s adb shell am start -W -n "$T/.Start" > "$out/target-start.txt"
for i in {1..100}; do grep -q 'PCMinimalTarget.*FOREGROUND .*recovering=false' "$out/logcat.txt" && break; sleep .1; done
grep -q 'PCMinimalTarget.*FOREGROUND .*recovering=false' "$out/logcat.txt"
old="$(adb shell pidof "$T" | tr -d '\r')"; [[ "$old" =~ ^[0-9]+$ ]]
printf '%s\n' "$old" > "$out/old-pid.txt"
adb shell input keyevent KEYCODE_HOME
sleep 1
if [[ "$mode" == preseed ]]; then
  timeout 6s adb shell am start-foreground-service -n "$H/.Helper" -a preseed > "$out/preseed.txt"
  for i in {1..50}; do grep -q 'PCMinimalHelper.*FOREGROUND mode=preseed' "$out/logcat.txt" && break; sleep .1; done
  grep -q 'PCMinimalHelper.*FOREGROUND mode=preseed' "$out/logcat.txt"
fi
adb shell dumpsys activity services > "$out/before.txt"
# Wait for actual app self-death, not a forced stop or synthetic background permission.
deadline=$((SECONDS+45))
while (( SECONDS < deadline )); do
  rc=0
  timeout 2s adb shell pidof "$T" > "$out/pid-poll.txt" 2> "$out/pid-poll.stderr" || rc=$?
  if [[ "$rc" == 1 && ! -s "$out/pid-poll.txt" && ! -s "$out/pid-poll.stderr" ]]; then
    printf '%s\n' "$rc" > "$out/absence-exit.txt"
    date -u +%FT%T.%NZ > "$out/absence-time.txt"
    # Kernel absence and ActivityManager death notification are independent boundaries.
    # Observe the already-running log stream before dispatch, rather than accepting an
    # early transition while the framework still accounts for the old process.
    source ./framework-death.sh
    if await_framework_death "$out/logcat.txt" "$T" "$old" "$out/framework-death.txt"; then
      timeout 5s adb shell am start-foreground-service -n "$H/.Helper" -a trigger > "$out/trigger.txt" 2>&1 || true
    else
      printf '%s\n' 'No trigger: framework death absent or replacement already observed' > "$out/trigger.txt"
    fi
    break
  fi
  sleep .04
done
test -s "$out/absence-exit.txt"
for i in {1..20}; do
  timeout 3s adb shell dumpsys activity services > "$out/service-$i.txt" || true
  sleep .3
done
adb shell pidof "$T" > "$out/final-pid.txt" || true
adb shell dumpsys activity services > "$out/after.txt"
date -u +%FT%TZ > "$out/end.txt"
