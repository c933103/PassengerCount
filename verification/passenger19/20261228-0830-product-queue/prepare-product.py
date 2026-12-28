#!/usr/bin/env python3
"""Revise generated diagnostic copies only; original acceptance unchanged."""
import sys,hashlib
from pathlib import Path
root=Path(sys.argv[1])
src=Path(__file__).resolve().parent
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def change(path,replacements):
    raw=path.read_text();s=raw
    for a,b in replacements:
        assert s.count(a)==1 and b not in s,a
        s=s.replace(a,b,1)
    t=s
    for a,b in reversed(replacements):t=t.replace(b,a,1)
    assert t==raw
    path.write_text(s)
if sys.argv[2]=="java":
    original=root/'tests/android/JournalLifecycleInstrumentation.java'
    p=root/'tests/android-api37-contrast/JournalLifecycleInstrumentation.java'
    assert blob(original.read_bytes())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
    assert blob(p.read_bytes())=='e59af86b2714dcdc12869225f7109498e4cc83df'
    a='                new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() -> {\n                    if (phase.equals("prepare-race")) {'
    b='''                if (phase.equals("prepare-race")) {
                    new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() ->
                        Log.i(TAG, "PCIT_QUEUE_PREDEATH pid=" + Process.myPid()), 7400);
                }
'''+a
    change(p,[(a,b)])
    assert blob(original.read_bytes())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
    assert blob(p.read_bytes())=='3ff0abf880c9632d13a12a1faad401b0fd2f21a7'
    (root/'android/build/queue-diagnostic-test-source.txt').write_text(blob(p.read_bytes())+'\n')
elif sys.argv[2]=="shell":
    p=root/'scripts/test-android-installed.image-contrast.generated.sh'
    a='    if [[ "${PASSENGER_PRESEED_FGS:-0}" == 1 ]]; then OUT="$OUT/preseed-control"; fi'
    b=a+'''
    [[ "${PASSENGER_QUEUE_COMPETITION:-}" =~ ^[01]$ ]] || exit 2
    OUT="$OUT/queue-${PASSENGER_QUEUE_COMPETITION}"
'''
    c='[[ "${PASSENGER_PRESEED_FGS:-0}" != 1 ]] || NAME="${NAME}_preseed"'
    d=c+'\nNAME="${NAME}_queue_${PASSENGER_QUEUE_COMPETITION}"'
    e='adb install "$ROOT/android/build/lifecycle-tests/PassengerCount-lifecycle-tests.apk" > "$OUT/install-tests.txt"'
    f=e+'''
if adb shell pm path app.passengercount.queuefixture | grep -q '^package:'; then exit 2; fi
(cd "$ROOT/android/build/queue-fixture" && sha256sum -c queue.sha256)
adb install "$ROOT/android/build/queue-fixture/queue.apk" > "$OUT/install-queue.txt"
cp "$ROOT/android/build/queue-fixture/"{queue.sha256,queue-verification.txt} "$OUT/"
cp "$ROOT/android/build/queue-diagnostic-test-source.txt" "$OUT/"
'''
    g='    adb logcat -d -v threadtime > "$OUT/logcat-final.txt" 2>&1 || true'
    h=g+'\n    adb logcat -d -b events -v threadtime > "$OUT/queue-final-events.txt" 2>&1 || true'
    change(p,[(a,b),(c,d),(e,f),(g,h)])
    p=root/'scripts/android-restart-race.api37-log-contrast.generated.sh'
    a='  launch_home\n  local oldpid'
    b='''  # Launch the same third UID's ordinary started service in every arm.
  race_capture "$OUT/queue-activity.txt" shell am start -W -n app.passengercount.queuefixture/.QueueActivity || return 2
  for pkg in app.passengercount app.passengercount.tests app.passengercount.queuefixture; do
    race_capture "$OUT/uid-$pkg.txt" shell cmd package list packages -U "$pkg" || return 2
  done
  python3 "$ROOT/scripts/product-queue-uid.diagnostic.py" "$OUT" || return 2
  launch_home
  local oldpid'''
    c='  live_offset=$(wc -c < "$OUT/logcat-live.txt")'
    d='''  race_capture "$OUT/queue-before-kill.txt" shell dumpsys activity services app.passengercount.queuefixture || return 2
  race_capture "$OUT/queue-pid.txt" shell pidof app.passengercount.queuefixture || return 2
  python3 "$ROOT/scripts/product-queue-uid.diagnostic.py" "$OUT" check || return 2
'''+c
    change(p,[(a,b),(c,d)])
    old=root/'scripts/live-schedule.diagnostic.py'
    raw=old.read_text()
    assert blob(old.read_bytes())=='dad91301426d7b6cbed83ab18f35e42fb7e6e56f'
    # The previous watcher remains the base. Extend readiness with a third-UID
    # event receipt while retaining every old marker, schedule and pidof gate.
    a='root=Path(out)\ndeadline=time.monotonic()+30'
    b='''root=Path(out)
import os,re
from event_gate_restart_queue import Events,schedule as queue_schedule,death as event_death,uid_stop,proc_start
mode=os.environ.get("PASSENGER_QUEUE_COMPETITION")
assert mode in ("0","1")
queue_pid=int((root/'queue-pid.txt').read_text().strip())
target_uid=int(json.loads((root/'queue-uid-proof.json').read_text())['app.passengercount'])
gate=Events(adb,serial,root/'product-system-event-gate.txt')
import atexit
atexit.register(gate.close)
assert gate.wait(lambda rows:len(rows)>0,2),"system events not live"
competition_marker=f'PassengerJournalTest: PCIT_QUEUE_PREDEATH pid={pid}'
seen_competition=False
deadline=time.monotonic()+30'''
    c="        if marker in line: seen_marker=True"
    d='''        if competition_marker in line:
            if seen_competition:sys.exit("DUPLICATE_QUEUE_PREDEATH")
            seen_competition=True
            if mode=="1":
                # Only a process of the separately installed debug queue fixture.
                k=subprocess.run([adb,'-s',serial,'shell','run-as','app.passengercount.queuefixture','kill','-9',str(queue_pid)],capture_output=True,timeout=2)
                (root/'queue-self-kill.txt').write_bytes(k.stdout+k.stderr)
                if k.returncode:sys.exit("QUEUE_SELF_KILL_FAILED")
                if not gate.wait(lambda rows:any(queue_schedule(l,'app.passengercount.queuefixture/.QueueService',1000) for l in rows),0.9):
                    sys.exit("QUEUE_COMPETITION_NOT_CONFIRMED")
        if marker in line: seen_marker=True'''
    e="        observed=time.monotonic_ns()"
    f='''        if not seen_competition:sys.exit("QUEUE_PREDEATH_NOT_OBSERVED")
        def ready(rows):
            return (any(event_death(l,int(pid),process) for l in rows)
                 and any(event_death(l,int(ui_pid),'app.passengercount') for l in rows)
                 and any(uid_stop(l,target_uid) for l in rows))
        if not gate.wait(ready,0.8):sys.exit("AMS_TARGET_UID_ABSENCE_UNVERIFIED")
        last=max(i for i,l in enumerate(gate.lines) if event_death(l,int(pid),process) or event_death(l,int(ui_pid),'app.passengercount'))
        if any(proc_start(l,target_uid,process) for l in gate.lines[last+1:]):sys.exit("AMS_REPLACEMENT_ALREADY_STARTED")
        observed=time.monotonic_ns()'''
    change(old,[(a,b),(c,d),(e,f)])
    (root/'scripts/event_gate_restart_queue.py').write_bytes((src.parent/'20261228-0818-restart-queue/event_gate.py').read_bytes())
    (root/'scripts/product-queue-uid.diagnostic.py').write_bytes((src/'uid.py').read_bytes())
else:raise SystemExit("unknown stage")
