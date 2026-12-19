#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/../.." && pwd)
source "$root/scripts/android-restart-race.sh"
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
cd "$scratch"
export SERIAL=emulator-5556
export ADB="$PWD/adb-fixture"
cat >"$ADB" <<'SH'
#!/usr/bin/env bash
set -euo pipefail
[[ "$*" == '-s emulator-5556 logcat -d -b main -v threadtime PassengerRaceTrigger:I *:S' ]] || exit 80
n=$(cat "$OUT/number"); n=$((n+1)); echo "$n" > "$OUT/number"
marker='01-01 00:00:01.000  1789  1789 I PassengerRaceTrigger: RACE_WARM_READY pid=1789 uid=10234'
case "$CASE:$n" in
retry255:1) printf '%s\n' "$marker"; exit 255 ;;
timeout:1) sleep 2.5; exit 99 ;;
clean_empty:1) printf '%s\n' '--------- beginning of main'; exit 0 ;;
permanent:*) printf '%s\n' "$marker"; exit 255 ;;
stderr:1) echo 'device offline' >&2; printf '%s\n' "$marker"; exit 0 ;;
duplicate:1) printf '%s\n%s\n' "$marker" "$marker"; exit 0 ;;
pid_conflict:1) printf '%s\n' "${marker/pid=1789/pid=27}"; exit 0 ;;
priority:1) printf '%s\n' "${marker/ I / W }"; exit 0 ;;
unterminated:1) printf '%s' "$marker"; exit 0 ;;
*) printf '%s\n' "$marker";;
esac
SH
chmod +x "$ADB"
for testcase in clean retry255 timeout clean_empty stderr duplicate pid_conflict priority unterminated permanent; do
 export CASE="$testcase" OUT="$(mktemp -d "$PWD/run-$testcase.XXXXXX")"; echo 0 > "$OUT/number"
 if race_wait_independent_warm > "$OUT/host.stdout" 2> "$OUT/host.stderr"; then rc=0; else rc=$?; fi
 n=$(cat "$OUT/number")
 if [[ "$testcase" == permanent ]]; then
   [[ "$rc" == 2 && "$n" == 20 && ! -f "$OUT/race-warm-logcat.txt" ]]
 else
   [[ "$rc" == 0 && -f "$OUT/race-warm-logcat.txt" ]]
   if [[ "$testcase" == clean ]]; then [[ "$n" == 1 ]]; else [[ "$n" == 2 ]]; fi
 fi
 first=$(cat "$OUT/race-warm-01.txt.exit-code.txt")
 case "$testcase" in retry255|permanent) [[ "$first" == 255 ]];; timeout) [[ "$first" == 124 ]];; *) [[ "$first" == 0 ]];; esac
 printf '%s result=%s attempts=%s first_exit=%s\n' "$testcase" "$rc" "$n" "$first"
done

