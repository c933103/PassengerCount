#!/usr/bin/env python3
"""Generate independent fixture/build/run copies. Leave original gate untouched."""
import sys, hashlib
from pathlib import Path
root=Path(sys.argv[1]).resolve()
src=Path(__file__).resolve().parent
prior=src.parent/"20261228-0800-restart-queue"
def replace(s,a,b):
    assert s.count(a)==1 and b not in s,a
    return s.replace(a,b,1)
def output(source,name,fn):
    original=(root/source).read_text()
    edited=fn(original)
    assert edited!=original
    p=root/name
    assert not p.exists(),p
    p.write_text(edited)
    assert (root/source).read_text()==original
def copy_fixture():
    d=root/'tests/sticky-probe'
    for name in ('QueueManifest.xml','QueueActivity.java','QueueService.java'):
        p=d/name
        assert not p.exists(),p
        p.write_bytes((prior/name).read_bytes())
copy_fixture()
def build(s):
    return replace(s,'(cd "$OUT" && sha256sum target.apk helper.apk > apk-sha256.txt)',
'''build queue QueueManifest.xml "$SRC/QueueActivity.java" "$SRC/QueueService.java"
(cd "$OUT" && sha256sum target.apk helper.apk queue.apk > apk-sha256.txt)''')
output('scripts/build-sticky-probe.sh','scripts/build-restart-queue.generated.sh',build)
def driver(s):
    s=replace(s,'import argparse,datetime,json,os,re,subprocess,time','import argparse,datetime,json,os,re,subprocess,time\nfrom qualify_restart_queue_diagnostic import classify\nfrom event_gate_restart_queue import Events,schedule,death,uid_stop,proc_start')
    s=replace(s,'HELPER_COMPONENT=HELPER+"/.HelperService"','HELPER_COMPONENT=HELPER+"/.HelperService"\nQUEUE="app.passengercount.queuefixture"\nCOMPETE=os.environ.get("QUEUE_COMPETITION")=="1"')
    s=replace(s,'        self.shell("am","force-stop",PKG)','''        self.shell("am","force-stop",QUEUE)
        p=self.shell("am","start","-W","-n",QUEUE+"/.QueueActivity")
        self.capture(d,"queue-activity",p)
        def queue_ready():
            state=self.shell("dumpsys","activity","services",QUEUE)
            self.capture(d,"queue-initial-services",state)
            return re.search(r"startRequested=true",state.stdout) and not re.search(r"isForeground=true",state.stdout)
        if not self.wait(queue_ready,8):raise RuntimeError("ordinary queue service not established")
        self.shell("am","force-stop",PKG)''')
    s=replace(s,'            rec["kill_begin_ns"]=time.monotonic_ns()','''            # The competitor must be an ordinary started service, never a foreground-app entry.
            # Both arms have the identical independently started competitor.
            q=self.shell("dumpsys","activity","services",QUEUE)
            self.capture(d,"queue-before-kill",q)
            if "startRequested=true" not in q.stdout or "isForeground=true" in q.stdout:
                raise RuntimeError("ordinary competitor no longer established")
            if QUEUE in active_fg_apps(self.shell("dumpsys","activity","services").stdout):
                raise RuntimeError("competitor unexpectedly registered as foreground")
            qp=valid_pid(self.shell("pidof",QUEUE).stdout)
            event_gate=Events(self.adb,self.serial,d/"live-events-gate.txt")
            if not event_gate.wait(lambda lines:len(lines)>0,2):raise RuntimeError("live Android event stream not ready")
            # run-as grants only the disposable fixture's own UID. The process name
            # is verified immediately before signal; never touch a system process.
            if COMPETE:
                k=self.shell("run-as",QUEUE,"kill","-9",str(qp),check=False)
                self.capture(d,"queue-self-kill",k)
                if k.returncode:raise RuntimeError("competitor UID self-kill failed")
                if not event_gate.wait(lambda rows:any(schedule(l,QUEUE+"/.QueueService",1000) for l in rows),2):
                    raise RuntimeError("ordinary competitor 1000ms schedule not confirmed before target death")
            rec["kill_begin_ns"]=time.monotonic_ns()''')
    s=replace(s,'            if scenario=="split":\n                surviving=valid_pid','''            # Kernel PID disappearance is not the same as AMS UID accounting.
            uid=int(re.search(r"uid:(\\d+)",(self.out/"target-uid.txt").read_text()).group(1))
            def ams_absence(rows):
                return any(death(l,old,TRACK) for l in rows) and any(death(l,ui,PKG) for l in rows) and any(uid_stop(l,uid) for l in rows)
            if not event_gate.wait(ams_absence,0.8):raise RuntimeError("Android target UID absence not yet confirmed")
            last_death=max(i for i,l in enumerate(event_gate.lines) if death(l,old,TRACK) or death(l,ui,PKG))
            if any(proc_start(l,uid,TRACK) for l in event_gate.lines[last_death+1:]):
                raise RuntimeError("target restarted before trigger; no qualified opportunity")
            if scenario=="split":
                surviving=valid_pid''')
    s=replace(s,'        finally:\n            # Evidence snapshot','        finally:\n            if "event_gate" in locals():event_gate.close()\n            # Evidence snapshot')
    s=replace(s,'                (d/"final-log.txt").write_text(self.log())','''                final=self.log()
                (d/"final-log.txt").write_text(final)
                rec["queueQualification"]=classify(final,COMPETE)
                # Both helper modes must actually enter their command during the
                # target absence. Warm re-promotion may not emit a new service-start event.
                stamp=lambda x: datetime.datetime.strptime("2000-"+x[:18],"%Y-%m-%d %H:%M:%S.%f")
                helpers=[stamp(l) for l in final.splitlines() if re.search(r"StickyHelper\\s*:\\s*HELPER TRIGGER pid=",l)]
                w=rec.get("eventWitness",{})
                old=rec.get("old_service_pid",-1)
                new=rec.get("terminal",{}).get("pid",-1)
                deaths=[stamp(l) for l in raw.splitlines() if re.search(r"am_proc_died: \\[0,"+str(old)+r",app\\.passengercount\\.stickyprobe:tracking,",l)]
                starts=[stamp(l) for l in raw.splitlines() if re.search(r"am_proc_start: \\[0,"+str(new)+r",\\d+,app\\.passengercount\\.stickyprobe:tracking,",l)]
                overlap=(len(deaths)==len(starts)==len(helpers)==1 and deaths[0]<helpers[0]<starts[0])
                rec["helperCommandDuringAbsence"]=overlap
                foreign=[]
                if len(deaths)==len(starts)==1:
                    for l in raw.splitlines():
                        if "am_foreground_service_start:" not in l:continue
                        if PKG in l or HELPER in l:continue
                        if deaths[0]<stamp(l)<starts[0]:foreign.append(l)
                rec["foreignForegroundEntriesDuringAbsence"]=foreign
                if foreign:rec["qualified"]=False
                if not rec["queueQualification"]["qualified"] or not overlap or not w.get("qualified"):rec["qualified"]=False''')
    # Keep the original full-UID absence/FGS checks and timing witnesses.
    start=s.index('    cases=[]\n    original=probe.read_mode')
    end=s.index('if __name__=="__main__"',start)
    s=s[:start]+'''    if os.environ.get("QUEUE_COMPETITION") not in ("0","1") or os.environ.get("QUEUE_HELPER_MODE") not in ("warm","cold"):
        raise SystemExit("missing matrix arm")
    uid_map={}
    for pkg in (PKG,HELPER,QUEUE):
        output=probe.shell("cmd","package","list","packages","-U",pkg).stdout
        match=re.fullmatch(r"package:"+re.escape(pkg)+r" uid:(\\d+)\\s*",output)
        if not match:raise SystemExit("missing exact fixture UID")
        uid_map[pkg]=int(match.group(1))
    if len(set(uid_map.values()))!=3:raise SystemExit("fixture UID collision")
    (probe.out/"fixture-uids.json").write_text(json.dumps(uid_map,indent=2)+"\\n")
    # Never apply background AppOps changes in this experiment.
    mode=os.environ["QUEUE_HELPER_MODE"]
    case=probe.run_case("queue-"+mode,explicit_allow=False,scenario_override="full-trigger",helper_mode=mode)
    (probe.out/"summary.json").write_text(json.dumps(case,indent=2)+"\\n")
    print(json.dumps(case,indent=2))
    return 0 if case["qualified"] else 2
'''+s[end:]
    return s
output('scripts/run-sticky-probe.py','scripts/run-restart-queue.generated.py',driver)
(root/'scripts/qualify_restart_queue_diagnostic.py').write_bytes((prior/'qualify.py').read_bytes())
(root/'scripts/event_gate_restart_queue.py').write_bytes((src/'event_gate.py').read_bytes())
def launch(s):
    s=replace(s,'IMAGE="system-images;android-$API;google_apis;x86_64"','IMAGE="system-images;android-$API;google_apis_playstore;x86_64"')
    s=replace(s,'/google_apis/x86_64/system.img','/google_apis_playstore/x86_64/system.img')
    s=s.replace('cmdline-tools/latest/bin','cmdline-tools/22.0/bin')
    s=replace(s,'-gpu swiftshader_indirect -accel on','-memory 4096 -gpu swiftshader -partition-size 8192 -accel on')
    s=replace(s,'$booted || { echo \'Boot incomplete\';exit 2; }', '''$booted || { echo 'Boot incomplete';exit 2; }
grep -Eq '^target=android-35$' "$ANDROID_AVD_HOME/$NAME.ini"
last_pair="";stable=0
for ((sample=0;sample<65;sample++)); do
    sf="$(adb shell pidof surfaceflinger 2>/dev/null | tr -d '\\r' || true)"
    ss="$(adb shell pidof system_server 2>/dev/null | tr -d '\\r' || true)"
    pair="$sf/$ss"
    if [[ -n "$sf" && -n "$ss" && "$pair" == "$last_pair" ]]; then stable=$((stable+1)); else stable=0; fi
    printf '%s\\t%s\\n' "$pair" "$stable" >> "$OUT/guest-health.tsv"
    last_pair="$pair"
    if ((stable>=30)); then break; fi
    sleep 1
done
((stable>=30))
adb shell getconf PAGE_SIZE | grep -Eq '^4096[[:space:]]*$'
adb shell getprop ro.build.type | grep -Eq '^user[[:space:]]*$'
adb shell cat /proc/meminfo > "$OUT/guest-before-install-meminfo.txt"
awk '/MemTotal:/ {if ($2>=3276800 && $2<=4194304) ok=1} END {exit !ok}' "$OUT/guest-before-install-meminfo.txt"''')
    s=replace(s,'app.passengercount.stickyhelper app.passengercount;','app.passengercount.stickyhelper app.passengercount.queuefixture app.passengercount;')
    s=replace(s,'python3 "$ROOT/scripts/run-sticky-probe.py"','''adb install "$ROOT/android/build/sticky-probe/queue.apk" > "$OUT/install-queue.txt"
python3 "$ROOT/scripts/run-restart-queue.generated.py"''')
    return s
output('scripts/test-sticky-probe.sh','scripts/test-restart-queue.generated.sh',launch)
