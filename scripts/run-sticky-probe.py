#!/usr/bin/env python3
"""Diagnostic-only, on a fresh owned hosted emulator. No PassengerCount code."""
import argparse,datetime,json,os,re,subprocess,time
from pathlib import Path

PKG="app.passengercount.stickyprobe"
TRACK=PKG+":tracking"
HELPER="app.passengercount.stickyhelper"
HELPER_COMPONENT=HELPER+"/.HelperService"
TAG=re.compile(r"StickyProbe\s*:\s*(ENTER|PROMOTED|DENIED|UNEXPECTED) pid=(\d+) nullIntent=(true|false) restricted=(true|false) type=(\d+)(?: exception=(\w+))?")
def parse_outcomes(log,oldpid,expected_type):
    rows=[]
    for line in log.splitlines():
        m=TAG.search(line)
        if not m:continue
        outcome,pid,null,restricted,stype,exception=m.groups()
        if int(pid)==oldpid or null!="true" or int(stype)!=expected_type:continue
        rows.append(dict(outcome=outcome,pid=int(pid),restricted=restricted=="true",exception=exception))
    # A single PID must first enter and then make a terminal decision.
    enters=set();terminal=[]
    for r in rows:
        if r["outcome"]=="ENTER":enters.add(r["pid"])
        elif r["pid"] in enters and r["outcome"] in ("PROMOTED","DENIED","UNEXPECTED"):terminal.append(r)
    return rows,terminal
def absence_is_valid(p):
    return p.returncode==1 and not p.stdout.strip() and not p.stderr.strip()
def appop_mode(raw):
    # Distinguish explicit recorded mode from absence; never write MODE_DEFAULT to represent no record.
    if "Uid mode:" in raw:raise ValueError("unexpected UID-level app-op override")
    m=re.search(r"^\s*RUN_ANY_IN_BACKGROUND:\s*(allow|ignore|deny|default|foreground)\b",raw,re.M)
    if m:return m.group(1)
    if re.search(r"No operations\.|Default mode:",raw,re.I):return "absent"
    raise ValueError("unrecognized app-op mode")
def appop_effective(raw):
    mode=appop_mode(raw)
    if mode!="absent":return mode
    m=re.search(r"Default mode:\s*(allow|ignore|deny|default|foreground)\b",raw)
    if m:return m.group(1)
    raise ValueError("no effective default reported")
def valid_pid(s):
    if not re.fullmatch(r"[1-9]\d*",s.strip()):raise ValueError("not exactly one PID")
    return int(s)
def active_fg_apps(raw):
    if not raw.startswith("ACTIVITY MANAGER SERVICES (dumpsys activity services)"):
        raise ValueError("unsupported services dump")
    result={}; current=None; in_section=False
    for line in raw.splitlines():
        if line.startswith("Active foreground apps - user "):
            in_section=True;current=None;continue
        if in_section:
            if m:=re.fullmatch(r"  #\d+: (\S+)",line):
                current=m.group(1)
            elif current and (m:=re.search(r"mNumActive=(\d+) mAppOnTop=(true|false)",line)):
                result[current]={"active":int(m.group(1)),"onTop":m.group(2)=="true"}
            elif line and not line.startswith(" "):
                in_section=False;current=None
    return result
def event_witness(raw, old, ui, new, uid):
    # Guest event timestamps, not host ADB dispatch times. The platform may
    # announce a new process before a helper enters foreground: that is NOT
    # a sweep opportunity during target absence.
    def ts(line):
        return datetime.datetime.strptime(line[:18], "%m-%d %H:%M:%S.%f")
    died={}; stopped=[]; starts=[]; demotions=[]; helper_starts=[]
    for line in raw.splitlines():
        if m:=re.search(r"am_proc_died: \[0,(\d+),app\.passengercount\.stickyprobe(?::tracking)?,",line):
            pid=int(m.group(1))
            if pid in (old,ui):died[pid]=ts(line)
        if re.search(r"am_uid_stopped: "+str(uid)+r"$",line):
            stopped.append(ts(line))
        if re.search(r"am_proc_start: \[0,"+str(new)+r","+str(uid)+r",app\.passengercount\.stickyprobe:tracking,",line):
            starts.append(ts(line))
        if "am_foreground_service_stop:" in line and "app.passengercount.stickyprobe/." in line:
            demotions.append(ts(line))
        if "am_foreground_service_start:" in line and "app.passengercount.stickyhelper/.HelperService" in line:
            helper_starts.append(ts(line))
    if set(died)!={old,ui} or len(starts)!=1:return {"qualified":False}
    last=max(died.values()); end=starts[0]
    if end<=last:return {"qualified":False}
    def rel(x):return round((x-last).total_seconds()*1000,3)
    return {"qualified":True,"absenceMs":rel(end),
            "uidStopDuringAbsence":any(last<=x<end for x in stopped),
            "helperStartedDuringAbsence":any(last<x<end for x in helper_starts),
            "helperStartOffsetsMs":[rel(x) for x in helper_starts],
            "foregroundStopOffsetsMs":[rel(x) for x in demotions if x>=last],
            "foregroundStopDuringAbsence":any(last<=x<end for x in demotions)}
class Probe:
    def __init__(self,adb,serial,out,kind):
        self.adb=adb; self.serial=serial;self.out=Path(out)
        self.kind=kind;self.expected_type=8 if kind=="location" else 1
        self.component=PKG+"/."+("LocationStickyService" if kind=="location" else "DataStickyService")
    def command(self,*args,check=True,timeout=15):
        p=subprocess.run([self.adb,"-s",self.serial,*args],capture_output=True,text=True,timeout=timeout)
        if check and p.returncode:raise RuntimeError("adb failed "+str(args[:3])+": "+p.stderr[:200])
        return p
    def shell(self,*args,check=True):
        return self.command("shell",*args,check=check)
    def log(self):
        return self.command("logcat","-d","-v","threadtime","StickyProbe:I","StickyHelper:I","ActivityManager:I","*:S").stdout
    def capture(self,d,name,p):
        (d/(name+".stdout")).write_text(p.stdout)
        (d/(name+".stderr")).write_text(p.stderr)
        (d/(name+".exit")).write_text(str(p.returncode)+"\n")
    def wait(self,fn,limit,step=.08):
        deadline=time.monotonic()+limit
        while time.monotonic()<deadline:
            val=fn()
            if val:return val
            time.sleep(step)
        return None
    def read_mode(self,d,name):
        p=self.shell("cmd","appops","get","--user","0",PKG,"RUN_ANY_IN_BACKGROUND")
        self.capture(d,name,p)
        return appop_mode(p.stdout)
    def set_mode(self,d,mode,name):
        p=self.shell("cmd","appops","set","--user","0",PKG,"RUN_ANY_IN_BACKGROUND",mode)
        self.capture(d,name,p)
        read=self.shell("cmd","appops","get","--user","0",PKG,"RUN_ANY_IN_BACKGROUND")
        self.capture(d,name+"-readback",read)
        if appop_effective(read.stdout)!=mode:raise RuntimeError("effective app-op state did not match requested fixture mode")
    def setup(self,d,explicit_allow=True,clear=True,home_dwell=0,warm_helper=True):
        # Fresh package state only; no adjustment of device-wide policy.
        self.shell("am","force-stop",PKG)
        self.shell("am","force-stop",HELPER)
        # Ensure stale notification/foreground-app bookkeeping from the previous
        # case is gone before launching either package. No policy changes.
        def clean_entries():
            r=self.shell("dumpsys","activity","services")
            self.capture(d,"preparation-global-services",r)
            rows=active_fg_apps(r.stdout)
            return PKG not in rows and HELPER not in rows
        if not self.wait(clean_entries,12,step=.3):
            raise RuntimeError("prior active-foreground-app entries still present")
        self.read_mode(d,"before-clear-mode")
        if clear:self.shell("pm","clear",PKG)
        self.read_mode(d,"after-clear-mode")
        if explicit_allow:self.set_mode(d,"allow","ordinary-control-mode")
        self.shell("pm","grant",PKG,"android.permission.ACCESS_COARSE_LOCATION")
        self.shell("pm","grant",PKG,"android.permission.ACCESS_FINE_LOCATION")
        self.command("logcat","-b","all","-c")
        h=self.shell("am","start","-W","-n",HELPER+"/.HelperActivity")
        self.capture(d,"helper-process-prewarm",h)
        if not self.wait(lambda:re.search(r"StickyHelper\s*:\s*HELPER PREWARM pid=",self.log()),5):
            raise RuntimeError("independent helper process prewarm not observed")
        if warm_helper:
            h=self.shell("am","start-foreground-service","-n",HELPER_COMPONENT,"-a","WARM")
            self.capture(d,"helper-warm",h)
            if not self.wait(lambda:"StickyHelper: HELPER WARM pid=" in self.log() or re.search(r"StickyHelper\s*:\s*HELPER WARM pid=",self.log()),5):
                raise RuntimeError("independent helper warm not observed")
        p=self.shell("am","start","-W","-n",PKG+"/.ProbeActivity","--ez","start","true","--es","kind",self.kind)
        self.capture(d,"activity-start",p)
        def initial():
            log=self.log()
            s=self.shell("dumpsys","activity","services",PKG).stdout
            (d/"initial-last-services.txt").write_text(s)
            (d/"initial-last-log.txt").write_text(log)
            if not re.search(r"StickyProbe\s*:\s*PROMOTED pid=\d+ nullIntent=false restricted=false type="+str(self.expected_type),log):return None
            if "isForeground=true" not in s:return None
            return s
        foreground=self.wait(initial,10)
        if not foreground:
            if re.search(r"StickyProbe\s*:\s*ENTER pid=\d+ nullIntent=false restricted=true",self.log()):
                raise RuntimeError("initial app reported background restriction; foreground not established")
            raise RuntimeError("initial foreground promotion not verified")
        (d/"initial-services.txt").write_text(foreground)
        ui=valid_pid(self.shell("pidof",PKG).stdout)
        service=valid_pid(self.shell("pidof",TRACK).stdout)
        if ui==service:raise RuntimeError("split process not established")
        old=self.log()
        if not re.search(r"PROMOTED pid="+str(service)+r" nullIntent=false",old):raise RuntimeError("initial log/session mismatch")
        self.shell("input","keyevent","KEYCODE_HOME")
        # Confirm UI no longer resumed before killing; foreground service retained.
        def background():
            a=self.shell("dumpsys","activity","activities").stdout
            lines=[l for l in a.splitlines() if ("mResumedActivity" in l or "topResumedActivity" in l) and "ActivityRecord" in l]
            return bool(lines) and all(PKG not in l for l in lines)
        if not self.wait(background,4):raise RuntimeError("UI remained resumed")
        if home_dwell:time.sleep(home_dwell)
        before=self.shell("dumpsys","activity","services",PKG).stdout
        (d/"before-kill-services.txt").write_text(before)
        if "isForeground=true" not in before:raise RuntimeError("foreground service not retained after HOME")
        return ui,service
    def run_case(self,mode,explicit_allow=True,clear=True,scenario_override=None,home_dwell=0,helper_mode="warm"):
        d=self.out/mode;d.mkdir(parents=True,exist_ok=True)
        rec={"mode":mode,"kind":self.kind,"qualified":False,"explicitAllow":explicit_allow,"clear":clear,"homeDwellSeconds":home_dwell,"helperMode":helper_mode}
        scenario=scenario_override or mode.removeprefix("fresh-")
        try:
            ui,old=self.setup(d,explicit_allow=explicit_allow,clear=clear,home_dwell=home_dwell,warm_helper=helper_mode=="warm")
            raw=(d/"after-clear-mode.stdout").read_text()
            rec.update(initialRecord=appop_mode(raw),initialEffective=appop_effective(raw))
            if not explicit_allow and rec["initialEffective"]!="allow":
                raise RuntimeError("fresh fixture is not ordinarily eligible; no mode override applied")
            rec.update(old_ui_pid=ui,old_service_pid=old)
            # Positive restriction control, applied only to the disposable test package.
            if scenario=="restricted":
                p=self.shell("cmd","appops","set","--user","0",PKG,"RUN_ANY_IN_BACKGROUND","ignore")
                self.capture(d,"restricted-set",p)
                state=self.shell("cmd","appops","get","--user","0",PKG,"RUN_ANY_IN_BACKGROUND")
                self.capture(d,"restricted-state",state)
                if not re.search(r"RUN_ANY_IN_BACKGROUND:\s*ignore",state.stdout):raise RuntimeError("restriction not established")
                s=self.shell("dumpsys","activity","services",PKG).stdout
                (d/"restricted-services.txt").write_text(s)
                if "isForeground=true" not in s:
                    rec.update(outcome="restriction_demoted_before_kill",qualified=True)
                    return rec
            targets=[old] if scenario=="split" else [ui,old]
            # run-as uses the debug fixture's own UID; never signal a different app/process.
            if valid_pid(self.shell("pidof",TRACK).stdout)!=old or valid_pid(self.shell("pidof",PKG).stdout)!=ui:
                raise RuntimeError("target identity changed before kill")
            # Wait on the actual foreground-app flag rather than an arbitrary
            # dwell. Counterbalanced arms have the identical readiness criterion.
            # The readiness test is read-only and completes before the kill.
            ready_start=time.monotonic_ns()
            attempts=0
            def target_not_top():
                nonlocal attempts
                attempts+=1
                g=self.shell("dumpsys","activity","services")
                self.capture(d,"before-kill-global-services-%02d"%attempts,g)
                rows=active_fg_apps(g.stdout)
                t=rows.get(PKG)
                if not t or t["active"]!=1:return None
                if t["onTop"]:return None
                return g,rows
            if scenario=="restricted":
                global_services=self.shell("dumpsys","activity","services")
                active=active_fg_apps(global_services.stdout)
                if PKG not in active or active[PKG]["active"]!=1:
                    raise RuntimeError("restricted control no longer has active record")
            else:
                state=self.wait(target_not_top,8,step=.15)
                if not state:raise RuntimeError("target never reached observed non-top active state")
                global_services,active=state
            self.capture(d,"immediately-before-kill-global-services",global_services)
            rec["nonTopWaitMs"]=round((time.monotonic_ns()-ready_start)/1e6,3)
            rec["nonTopReadAttempts"]=attempts
            rec["beforeKillActiveFgApps"]={k:active[k] for k in (PKG,HELPER) if k in active}
            if helper_mode=="warm" and (HELPER not in active or active[HELPER]["active"]!=1):
                raise RuntimeError("warm helper active record not verified")
            if helper_mode!="warm" and HELPER in active:
                raise RuntimeError("cold helper foreground-app record not absent")
            helper_pid=self.shell("pidof",HELPER,check=False)
            self.capture(d,"before-kill-helper-pid",helper_pid)
            # Same cached process preparation for all arms. A cold FGS means
            # no active-foreground-app record, not necessarily a cold process.
            # Retain process-presence evidence; a cold-process restart can
            # miss the measured UID absence and is not credited as overlap.
            rec["beforeKillHelperPid"]=valid_pid(helper_pid.stdout) if helper_pid.returncode==0 else None
            if helper_mode=="warm" and rec["beforeKillHelperPid"] is None:
                raise RuntimeError("warm helper process was absent")
            if rec["beforeKillHelperPid"] is None and not absence_is_valid(helper_pid):
                raise RuntimeError("helper process observation invalid")
            rec["beforeKillRecord"]=self.read_mode(d,"immediately-before-kill-mode")
            rec["beforeKillEffective"]=appop_effective((d/"immediately-before-kill-mode.stdout").read_text())
            if scenario!="restricted" and rec["beforeKillEffective"]!="allow":
                raise RuntimeError("ordinary eligibility changed before kill")
            rec["kill_begin_ns"]=time.monotonic_ns()
            kill=self.shell("run-as",PKG,"kill","-9",*(str(p) for p in targets),check=False)
            rec["kill_end_ns"]=time.monotonic_ns()
            self.capture(d,"kill",kill)
            if kill.returncode!=0:raise RuntimeError("fixture self-UID kill failed")
            # Require a real no-match exit, never infer absence from empty output on success.
            names=[TRACK] if scenario=="split" else [PKG,TRACK]
            deadline=time.monotonic()+.85
            absence=None
            for i in range(8):
                p=self.shell("pidof",*names,check=False)
                self.capture(d,"absence-%02d"%i,p)
                if absence_is_valid(p):
                    absence=time.monotonic_ns();break
                if p.returncode not in (0,1) or p.stderr.strip() or time.monotonic()>=deadline:break
                time.sleep(.025)
            if absence is None:raise RuntimeError("process absence not demonstrated")
            rec["absence_ns"]=absence
            if scenario=="split":
                surviving=valid_pid(self.shell("pidof",PKG).stdout)
                if surviving!=ui:raise RuntimeError("service-only scope not confirmed")
                rec["ui_survived"]=True
            if scenario in ("split","full-trigger"):
                rec["trigger_begin_ns"]=time.monotonic_ns()
                p=self.shell("am","start-foreground-service","-n",HELPER_COMPONENT,"-a","TRIGGER")
                rec["trigger_end_ns"]=time.monotonic_ns()
                self.capture(d,"trigger",p)
                if re.search(r"Error|Exception|Permission Denial",p.stdout+p.stderr):raise RuntimeError("helper trigger rejected")
            # No app launches after death. Capture real stock automatic restart or denial.
            def observed():
                log=self.log()
                _,terms=parse_outcomes(log,old,self.expected_type)
                if scenario in ("split","full-trigger") and not re.search(r"StickyHelper\s*:\s*HELPER TRIGGER pid=",log):return None
                if terms:return log,terms
                return None
            rec["observation_start_ns"]=time.monotonic_ns()
            got=self.wait(observed,20,step=.2)
            rec["observation_end_ns"]=time.monotonic_ns()
            log=self.log();(d/"terminal-log.txt").write_text(log)
            rows,terms=parse_outcomes(log,old,self.expected_type)
            rec["restart_rows"]=rows
            if scenario in ("split","full-trigger") and not re.search(r"StickyHelper\s*:\s*HELPER TRIGGER pid=",log):raise RuntimeError("helper foreground trigger not witnessed")
            service_dump=self.shell("dumpsys","activity","services",PKG).stdout
            (d/"terminal-services.txt").write_text(service_dump)
            if got:
                t=got[1][0];rec["terminal"]=t
                if t["outcome"]=="PROMOTED":
                    actual=self.shell("pidof",TRACK,check=False)
                    if actual.returncode or valid_pid(actual.stdout)!=t["pid"] or "isForeground=true" not in service_dump:
                        if "not allowed due to bg restriction" in log and PKG in log and t["restricted"]:
                            rec["outcome"]="returned_but_restricted_without_promotion"
                        else:raise RuntimeError("promotion did not remain on the new service PID")
                    else:rec["outcome"]="recovered"
                elif t["outcome"]=="DENIED" and t["exception"]=="ForegroundServiceStartNotAllowedException":
                    rec["outcome"]="denied"
                else:
                    rec["outcome"]="unexpected_exception"
            else:rec["outcome"]="no_terminal_observed_within_20s"
            rec["terminalRecord"]=self.read_mode(d,"terminal-mode")
            rec["terminalEffective"]=appop_effective((d/"terminal-mode.stdout").read_text())
            rec["qualified"]=True
        except (RuntimeError,ValueError,subprocess.TimeoutExpired) as exc:
            rec.update(outcome="unqualified",detail=str(exc))
        finally:
            # Evidence snapshot before resetting the fixture package's own app-op.
            try:
                raw=self.command("logcat","-d","-b","events","-v","threadtime").stdout
                (d/"events.txt").write_text(raw)
                if scenario!="split" and "terminal" in rec:
                    uidraw=(self.out/"target-uid.txt").read_text()
                    uid=int(re.search(r"uid:(\d+)",uidraw).group(1))
                    rec["eventWitness"]=event_witness(raw,rec["old_service_pid"],rec["old_ui_pid"],rec["terminal"]["pid"],uid)
                    w=rec["eventWitness"]
                    w["targetNotTopBeforeKill"] = not rec["beforeKillActiveFgApps"][PKG]["onTop"]
                    w["coldSweepOpportunity"] = (helper_mode=="cold" and w.get("qualified") is True
                        and w["targetNotTopBeforeKill"] and w.get("uidStopDuringAbsence") is True
                        and w.get("helperStartedDuringAbsence") is True)
                    if not w.get("qualified"):rec["qualified"]=False
                (d/"final-log.txt").write_text(self.log())
            except Exception as exc:rec["evidence_error"]=type(exc).__name__;rec["qualified"]=False
            if scenario=="restricted":
                try:
                    self.set_mode(d,"allow","restricted-restore-controlled-baseline")
                except (RuntimeError,ValueError,subprocess.TimeoutExpired):rec["qualified"]=False;rec["restore_error"]=True
            (d/"result.json").write_text(json.dumps(rec,indent=2)+"\n")
        return rec

def main():
    p=argparse.ArgumentParser();p.add_argument("--adb",required=True);p.add_argument("--serial",required=True);p.add_argument("--out",required=True);p.add_argument("--kind",choices=["location","dataSync"],required=True);a=p.parse_args()
    if os.environ.get("CI")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted" or a.serial!="emulator-5556":raise SystemExit("refusing non-disposable device")
    probe=Probe(a.adb,a.serial,a.out,a.kind)
    probe.out.mkdir(parents=True,exist_ok=True)
    uid=probe.shell("cmd","package","list","packages","-U",PKG).stdout
    (probe.out/"target-uid.txt").write_text(uid)
    if not re.search(r"package:"+re.escape(PKG)+r" uid:\d+",uid):raise SystemExit("target UID unavailable")
    cases=[]
    original=probe.read_mode(probe.out,"fresh-install-mode")
    original_effective=appop_effective((probe.out/"fresh-install-mode.stdout").read_text())
    try:
        # All ordinary cases keep real untouched default policy. Counterbalance
        # cold/no helper/warm order so a first-run boot effect cannot define a group.
        sequences=(("none","cold","warm"),("cold","warm","none"),("warm","none","cold"),("none","warm","cold"),("warm","cold","none"),("cold","none","warm"))
        for repeat,order in enumerate(sequences):
            for mode in order:
                scenario="full-no-trigger" if mode=="none" else "full-trigger"
                cases.append(probe.run_case(f"sweep-{repeat}-{mode}",explicit_allow=False,
                                            scenario_override=scenario,helper_mode=mode))
        # Separate service-only control and actual restriction control after
        # every ordinary observation; no policy writes in the tested cohorts.
        cases.append(probe.run_case("fresh-split",explicit_allow=False))
        cases.append(probe.run_case("restricted"))
    finally:
        try:
            if original=="absent":
                p=probe.shell("cmd","appops","reset","--user","0",PKG)
                probe.capture(probe.out,"restore-fresh-mode",p)
            else:probe.set_mode(probe.out,original,"restore-fresh-mode")
            restored_mode=probe.read_mode(probe.out,"fresh-mode-restored")
            restored_effective=appop_effective((probe.out/"fresh-mode-restored.stdout").read_text())
            restored=restored_effective==original_effective
        except (RuntimeError,ValueError,subprocess.TimeoutExpired):restored=False
        (probe.out/"mode-restore.json").write_text(json.dumps({"original":original,"originalEffective":original_effective,"restored":restored,"finalRecord":locals().get("restored_mode"),"finalEffective":locals().get("restored_effective")},indent=2)+"\n")
    (probe.out/"summary.json").write_text(json.dumps({"ordinaryPolicy":"untouched default; observed non-top target readiness; cold, warm and no helper; actual overlap independently qualified","cases":cases,"originalModeRestored":restored},indent=2)+"\n")
    print(json.dumps(cases,indent=2))
    # A reproduced denial is an observation, not successful original acceptance.
    return 0 if len(cases)==20 and all(x["qualified"] for x in cases) and restored else 2
if __name__=="__main__":raise SystemExit(main())
