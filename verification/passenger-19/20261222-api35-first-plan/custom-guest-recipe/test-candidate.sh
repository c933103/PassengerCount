#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
d="$(mktemp -d)"; trap 'rm -rf "$d"' EXIT
bash -n build-and-analyze.sh
python3 make-diagnostic-harness.py exact-installed.sh > "$d/harness.sh"
bash -n "$d/harness.sh"
cp exact-installed.sh "$d/wrong.sh"; printf '# different\n' >> "$d/wrong.sh"
! python3 make-diagnostic-harness.py "$d/wrong.sh" > "$d/no-harness.sh" 2> "$d/rejected"
grep -q 'source must be the exact' "$d/rejected"
printf '%s\n' 'PASS: transformed exact harness syntax; altered input rejected'
mkdir -p "$d/evidence/no-trigger-control"
cp synthetic-memory.log "$d/evidence/logcat-final.txt"
cp synthetic-queue.log "$d/evidence/no-trigger-control/logcat-final.txt"
python3 decode-harness-logs.py "$d/evidence" > "$d/report.json"
python3 - "$d/report.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))
assert r['evidence']=='custom AOSP diagnostic, not acceptance'
a,b=r['results']
assert a['plannedDelayMs']==b['plannedDelayMs']==20000
assert a['ifNoMemoryExtraMs']==1000 and b['ifNoPendingMs']==1000
PY
rm "$d/evidence/no-trigger-control/logcat-final.txt"
rc=0; python3 decode-harness-logs.py "$d/evidence" > "$d/partial.json" || rc=$?
[[ "$rc" == 2 ]]; grep -q 'missing or oversized final log' "$d/partial.json"
printf '%s\n' 'PASS: both diagnostic lanes decode and distinguish equal measured plans; absent control fails closed'
python3 make-diagnostic-harness.py exact-installed.sh > "$d/harness.sh"
# Both stage functions and the acceptance tail remain byte-identical. No app
# changes, fake GPS proof, changed process-death windows, or different fixture.
python3 - "$d/harness.sh" <<'PY'
import pathlib,sys
o=pathlib.Path('exact-installed.sh').read_text()
a=pathlib.Path(sys.argv[1]).read_text()
tail='adb install "$ROOT/android/build/PassengerCount.apk"'
assert o[o.index(tail):] == a[a.index(tail):]
assert 'system-images;android-35;google_apis' not in a
assert ' -accel on' in a
PY
printf '%s\n' 'PASS: exact install-through-GPS/process-fixture body unchanged; no SDK stock-image fallback'
mkdir -p "$d/aosp/build" "$d/aosp/.repo" "$d/app" "$d/result"; touch "$d/aosp/build/envsetup.sh"
if [[ ! -r /dev/kvm || ! -w /dev/kvm ]]; then
  rc=0
  bash build-and-analyze.sh "$d/aosp" "$d/app" "$d/result" > "$d/guard.log" 2>&1 || rc=$?
  [[ "$rc" == 2 ]]; grep -q 'KVM unavailable' "$d/result/blocked.txt"
  [[ ! -e "$d/result/app" ]]
  printf '%s\n' 'PASS: real current-host missing KVM blocks CLI before source or app changes'
fi
