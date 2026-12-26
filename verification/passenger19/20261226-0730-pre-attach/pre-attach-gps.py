"""Synthetic diagnostic app's opt-in durable-append log witness.
This is not original APK acceptance; no UI or instrumentation reattachment.
Reads only the specific test log tag and scoped AMS state, never sandbox files.
"""
import argparse,hashlib,json,os,pathlib,re,subprocess,time
PACKAGE="app.passengercount"
PROCESS=PACKAGE+":tracking"
LIMIT=1048576
ROW=re.compile(r"^\s*\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3}\s+(\d+)\s+\d+\s+I\s+PCITGpsWitness\s*:\s+survey=pcit-crash-race nativeId=([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}) tokenProof=([0-9a-f]{64}) timestamp=(\d+)$")
def digest(raw):return hashlib.sha256(raw).hexdigest()
def restored(result):
    if (result.get("outcome") not in ("foreground-restored","foreground-observed-no-trigger")
            or result.get("foreground") is not True or result.get("process") != PROCESS):
        raise ValueError("missing positive classifier result")
    pid,old=result.get("newPid"),result.get("oldPid")
    if any(not isinstance(p,str) or not p.isdecimal() or int(p)<=0 for p in (pid,old)) or pid==old:
        raise ValueError("invalid replacement PID")
    return pid,old
def rows(raw):
    if len(raw)>LIMIT:raise ValueError("oversized witness log")
    return [m.groups() for line in raw.decode().splitlines() if (m:=ROW.fullmatch(line))]
def new_append(before,after,pid,old):
    prior,current=rows(before),rows(after)
    if len(current)<len(prior) or current[:len(prior)]!=prior:
        raise ValueError("witness log prefix unavailable or rotated")
    old_rows=[r for r in prior if r[0]==old]
    if not old_rows:raise ValueError("missing old process's durable fixture append")
    proofs={r[2] for r in old_rows}
    if len(proofs)!=1:raise ValueError("old fixture token identity not unique")
    ids={r[1] for r in prior}
    timestamps=[int(r[3]) for r in prior if r[0] in (old,pid)]
    for row in current[len(prior):]:
        if row[1] in ids:raise ValueError("duplicate GPS witness identity")
        ids.add(row[1])
        if row[0]!=pid:continue
        if row[2] not in proofs:raise ValueError("restart changed fixture token")
        if int(row[3])>max(timestamps):
            return {"nativeId":row[1],"timestamp":int(row[3]),"tokenProofMatchesOld":True}
    return None
def fg_owned(dump,pid):
    blocks=re.split(r"(?=^\s*\* (?:(?:Pending|Restarting|Destroy) )?ServiceRecord\{)",dump,flags=re.M)
    expected=[b for b in blocks if re.match(r"^\s*\* ServiceRecord\{[^\n]* app\.passengercount/\.TrackService(?:[ }])",b)]
    return len(expected)==1 and bool(re.search(r"app=ProcessRecord\{[^\n]* "+re.escape(pid)+r":"+re.escape(PROCESS)+r"/",expected[0])
                            and re.search(r"^\s*isForeground=true(?:\s|$)",expected[0],re.M))
def adb(*argv,allow_absent=False):
    command = [os.environ["PCIT_ADB"], "-s", os.environ["PCIT_SERIAL"], *argv]
    out = subprocess.run(command, capture_output=True, timeout=4)
    if out.stderr or out.returncode not in ((0,1) if allow_absent else (0,)):
        raise ValueError("ADB read-only observation failed: "+argv[0])
    if out.returncode==1 and out.stdout.strip():raise ValueError("ambiguous missing process")
    if len(out.stdout)>LIMIT:raise ValueError("oversized observation")
    return out.stdout
def same_process(pid):
    if adb("shell","pidof",PROCESS,allow_absent=True).decode().strip()!=pid:
        raise ValueError("tracking PID changed or missing")
    if adb("shell","pidof",PACKAGE,allow_absent=True).strip():
        raise ValueError("UI process exists before reattachment")
def snapshot():
    return adb("logcat","-d","-v","threadtime","-s","PCITGpsWitness:I")
def witness(result,out):
    pid,old=restored(result);same_process(pid)
    svc=adb("shell","dumpsys","activity","services",PACKAGE)
    if not fg_owned(svc.decode(),pid):raise ValueError("replacement not foreground at baseline")
    before=snapshot();same_process(pid)
    (out/"pre-attach-before.log").write_bytes(before)
    (out/"pre-attach-before-services.txt").write_bytes(svc)
    deadline=time.monotonic()+25
    while time.monotonic()<deadline:
        same_process(pid);after=snapshot();same_process(pid)
        match=new_append(before,after,pid,old)
        if match:
            final=adb("shell","dumpsys","activity","services",PACKAGE);same_process(pid)
            if not fg_owned(final.decode(),pid):raise ValueError("replacement not foreground at final observation")
            (out/"pre-attach-after.log").write_bytes(after)
            (out/"pre-attach-after-services.txt").write_bytes(final)
            return {"status":"verified-diagnostic-pre-reattachment-durable-gps","replacementPid":pid,"baselineSha256":digest(before),"finalSha256":digest(after),**match}
        time.sleep(1)
    raise ValueError("no fresh synced GPS append witnessed within 25 seconds")
def main():
    p=argparse.ArgumentParser();p.add_argument("result",type=pathlib.Path);p.add_argument("out",type=pathlib.Path);a=p.parse_args()
    try:
        result=witness(json.loads(a.result.read_text()),a.out);code=0
    except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as exc:
        result={"status":"unverified","reason":str(exc)};code=2
    (a.out/"pre-attach-gps-receipt.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result));return code
if __name__=="__main__":raise SystemExit(main())
