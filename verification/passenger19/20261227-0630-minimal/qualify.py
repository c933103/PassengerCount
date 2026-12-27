#!/usr/bin/env python3
"""Qualification of a synthetic test only. No original PassengerCount gate is changed."""
import hashlib,json,re,sys
from pathlib import Path
T="app.pcdiagnostic.target"
H="app.pcdiagnostic.helper"
def qualified(base:Path,arm:str):
    def read(name): return (base/name).read_text(errors="strict")
    before=read("before.txt")
    def active(pkg):
        return re.search(r"(?m)^\s*#\d+: "+re.escape(pkg)+r"\n\s*mNumActive=(\d+) mAppOnTop=(true|false)",before)
    t,h=active(T),active(H)
    assert t and t.groups()==("1","false"),"target must be active and non-top before death"
    assert (h is None if arm=="new-entry" else h and h.groups()==("1","false")),"wrong helper registration state"
    assert read("absence-exit.txt").strip()=="1" and not read("pid-poll.txt") and not read("pid-poll.stderr"),"actual process absence unverified"
    old=read("old-pid.txt").strip()
    assert re.fullmatch(r"\d+",old)
    log=read("logcat.txt"); lines=log.splitlines()
    def first(p,start=0):
        return next(((i,m) for i,line in enumerate(lines[start:],start) if (m:=re.search(p,line))),None)
    marker=first(r"PCMinimalTarget\s*:\s*SELF_DEATH pid="+old+r"\b")
    assert marker,"missing self-termination marker"
    died=first(r"ActivityManager\s*:\s*Process "+re.escape(T)+r" \(pid "+old+r"\) has died",marker[0])
    assert died,"missing framework death notification"
    entered=first(r"PCMinimalHelper\s*:\s*ENTRY mode=trigger pid=\d+",died[0])
    promoted=first(r"PCMinimalHelper\s*:\s*FOREGROUND mode=trigger pid=\d+",died[0])
    start=first(r"ActivityManager\s*:\s*Start proc (\d+):"+re.escape(T)+r"/",died[0])
    assert entered and promoted and start and died[0]<entered[0]<=promoted[0]<start[0],"helper transition did not precede replacement process"
    new=start[1][1];assert new!=old
    entry=first(r"PCMinimalTarget\s*:\s*ENTRY pid="+new+r" recovering=true",start[0])
    assert entry,"sticky recovery entry missing"
    denied=first(r"PCMinimalTarget\s*:\s*DENIED pid="+new+r" recovering=true",entry[0])
    foreground=first(r"PCMinimalTarget\s*:\s*FOREGROUND pid="+new+r" recovering=true",entry[0])
    assert bool(denied)^bool(foreground),"ambiguous foreground result"
    reset=first(r"AppOps\s*:\s*Operation not started: .*pkg="+re.escape(T)+r"\(.*\) op=START_FOREGROUND",died[0])
    return {"old":old,"new":new,"result":"denied" if denied else "foreground",
        "resetDuringAbsence":bool(reset and entered[0]<reset[0]<start[0]),
        "beforeHelper":None if h is None else int(h[1]),
        "lines":{k:i[0]+1 if i else None for k,i in {"marker":marker,"death":died,"entered":entered,"promoted":promoted,"new":start,"reentry":entry,"denied":denied,"foreground":foreground,"reset":reset}.items()},
        "sha256":{f:hashlib.sha256((base/f).read_bytes()).hexdigest() for f in ["logcat.txt","before.txt","after.txt","apks.sha256","fingerprint.txt","absence-exit.txt","target-package.txt"]}}
def compare(root):
    a=qualified(root/"new-entry","new-entry")
    b=qualified(root/"preseed","preseed")
    for f in ["apks.sha256","fingerprint.txt"]:
        assert a["sha256"][f]==b["sha256"][f],"mismatched "+f
    return {"scope":"minimal standalone synthetic diagnostic; not original app acceptance","arms":{"new-entry":a,"preseed":b},"matchingPreReplacementResetAndDenial":a["result"]=="denied" and a["resetDuringAbsence"] and b["result"]=="foreground" and not b["resetDuringAbsence"]}
if __name__=="__main__":
    root=Path(sys.argv[1])
    try:
        receipt=compare(root)
    except (AssertionError,OSError,UnicodeError) as ex:
        print(json.dumps({"status":"unqualified","reason":str(ex)},indent=2));raise SystemExit(2)
    print(json.dumps(receipt,indent=2))
