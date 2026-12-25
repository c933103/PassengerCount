"""Generate a temporary launcher from the exact stock fixture, keeping test semantics."""
from pathlib import Path
import sys,hashlib
source,destination=map(Path,sys.argv[1:]);raw=source.read_bytes();assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='7d4d16f11b4f0848d9b96c8eed3a32f53b173e3c'
s=raw.decode()
def edit(old,new):
 global s
 assert s.count(old)==1,old
 s=s.replace(old,new)
edit(' -no-window -no-audio -no-boot-anim -no-snapshot ', ' -writable-system -no-window -no-audio -no-boot-anim -no-snapshot ')
edit('adb install "$ROOT/android/build/sticky-probe/target.apk"', 'bash "$ROOT/verification/passenger19/20261225-0208-absence-framework/apply-test-framework.sh" "$ADB" "$SERIAL" "$API" "${PC_PATCH_MODE:?}" "$OUT" "$ROOT/verification/passenger19/20261225-0208-absence-framework"\nadb install "$ROOT/android/build/sticky-probe/target.apk"')
edit('python3 "$ROOT/scripts/run-sticky-probe.py" --adb "$ADB" --serial "$SERIAL" --out "$OUT" --kind "$KIND"\n','''rc=0; force_stop_rc=0
python3 "$ROOT/scripts/run-sticky-probe.py" --adb "$ADB" --serial "$SERIAL" --out "$OUT" --kind "$KIND" || rc=$?
python3 "$ROOT/verification/passenger19/20261225-0208-absence-framework/user-stop-control.py" "$ROOT" "$ADB" "$SERIAL" "$OUT" "$KIND" || force_stop_rc=$?
printf '%s\\t%s\\n' "$rc" "$force_stop_rc" > "$OUT/combined-status.tsv"
if test "$rc" -ne 0; then exit "$rc"; fi
exit "$force_stop_rc"
''')
assert not destination.exists();destination.write_text(s)
