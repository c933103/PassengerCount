#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
source "$root/scripts/android-restart-race.sh"
d=$(mktemp -d);trap 'rm -rf "$d"' EXIT
cat > "$d/stale" <<'LOG'
12-24 22:16:17.005 I PassengerJournalTest: ALL_PACKAGE_KILL pid=6588 name=app.passengercount
12-24 22:16:17.005 I PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-race pid=6814
12-24 22:16:17.021 I ActivityManager: Process app.passengercount:tracking (pid 6814) has died: prcp FGS
12-24 22:16:17.023 W ActivityManager: Scheduling restart of crashed service app.passengercount/.TrackService in 1000ms for start-requested
LOG
cp "$d/stale" "$d/ready"
echo "12-24 22:16:17.056 I ActivityManager: Process app.passengercount (pid 6588) has died: prev LAST" >> "$d/ready"
full(){ race_scheduling_ready "$1" 6814 app.passengercount:tracking race 6588 app.passengercount; }
fails(){ if "$@"; then echo "unexpected qualification: $*" >&2;exit 1;fi; }
fails full "$d/stale"
full "$d/ready"
{ head -1 "$d/ready"; tail -1 "$d/ready"; sed -n '2,4p' "$d/ready"; } > "$d/ui-first"
full "$d/ui-first"
sed '/ALL_PACKAGE_KILL/d' "$d/ready" > "$d/no-kill";fails full "$d/no-kill"
sed 's/(pid 6588)/(pid 1111)/' "$d/ready" > "$d/wrong-ui";fails full "$d/wrong-ui"
sed '/Scheduling restart/d' "$d/ready" > "$d/no-schedule";fails full "$d/no-schedule"
cp "$d/ready" "$d/restarted"
echo "12-24 22:16:18.033 I ActivityManager: Start proc 7138:app.passengercount:tracking/u0a209 for service" >> "$d/restarted"
fails full "$d/restarted"
sed 's/prepare-race/prepare-split/' "$d/stale" > "$d/split"
race_scheduling_ready "$d/split" 6814 app.passengercount:tracking split 6588 app.passengercount
: > "$d/absent";: > "$d/stderr"
race_absence_ready 1 "$d/absent" "$d/stderr" "$d/ready" app.passengercount 6588
fails race_absence_ready 0 "$d/absent" "$d/stderr" "$d/ready" app.passengercount 6588
fails race_absence_ready 2 "$d/absent" "$d/stderr" "$d/ready" app.passengercount 6588
fails race_absence_ready 1 "$d/absent" "$d/stderr" "$d/stale" app.passengercount 6588
echo 7138 > "$d/absent"
fails race_absence_ready 1 "$d/absent" "$d/stderr" "$d/ready" app.passengercount 6588
: > "$d/absent";echo failure > "$d/stderr"
fails race_absence_ready 1 "$d/absent" "$d/stderr" "$d/ready" app.passengercount 6588
echo '14 readiness, native absence and service-only controls passed'
