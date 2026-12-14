"""Read only target-track and ServiceMap states from the two synthetic QA archives."""
from pathlib import Path
import hashlib,json,re,sys,zipfile
EXPECTED={
 "16720772752":"6b9330be4d196b1a714f584c3943d9fcf4d6cc28e023dfae62fc48a6c0ac00e8",
 "16720933245":"f70c5d76301f7f01acc6f5ac11098c58f4a035c022e5e839afa54ba7a9f5bc09"}
ARMS={"":"interleaved-helper","no-trigger-control/":"no-interleaved-helper"}
def one(pattern,s):
    x=re.findall(pattern,s,re.M)
    if len(x)>1:raise ValueError("ambiguous scoped match")
    return x[0] if x else None
def fields(s):
    rec=one(r"^ *\* ServiceRecord\{([0-9a-f]+) u0 app\.passengercount/\.TrackService [^\n]+\}\n((?: +[^\n]*\n)+)",s)
    ret={}
    if rec:
        tok,body=rec
        for name in ("isForeground","startRequested","startForegroundCount","mAllowStart_noBinding","mAllowWiu_noBinding"):
            y=one(r"^ +"+name+r"=([A-Za-z0-9_]+)",body)
            if y is None:raise ValueError("incomplete target service record")
            ret[name]=y
        app=one(r"^ +app=(null|ProcessRecord\{[^\n]*\})$",body)
        if app is None:raise ValueError("missing app field")
        ret["processAttached"]=app!="null"
    else: tok=None
    reg=one(r"^  #\d+: app\.passengercount\n(?:    mLabel=[^\n]*\n)?    mNumActive=(\d+) mAppOnTop=(true|false) mShownWhileTop=(?:true|false) mShownWhileScreenOn=(?:true|false)\n",s)
    ret["activeRegistry"]=None if not reg else {"numActive":int(reg[0]),"appOnTop":reg[1]=="true"}
    h=one(r"^  Handler - user 0:\n    Handler \(com\.android\.server\.am\.ActiveServices\$ServiceMap\) \{[0-9a-f]+\} @ (\d+)\n((?: +[^\n]*\n)+)",s)
    ret["pendingUpdateUptimeMs"]=[]
    if h:
        for v in re.findall(r"^ +Message \d+: \{ when=\+(\d+)ms what=2 target=com\.android\.server\.am\.ActiveServices\$ServiceMap \}",h[1],re.M):
            ret["pendingUpdateUptimeMs"].append(int(h[0])+int(v))
    return tok,ret
def archive(p):
    digest=hashlib.file_digest(p.open("rb"),"sha256").hexdigest()
    if EXPECTED.get(p.stem)!=digest:raise ValueError("wrong immutable input")
    out={}
    with zipfile.ZipFile(p) as z:
        for prefix,name in ARMS.items():
            before=prefix+"race-before-services.txt"
            pattern=re.compile(re.escape(prefix)+r"race-observation\.[A-Za-z0-9]+/services\.txt")
            captures=sorted(n for n in z.namelist() if pattern.fullmatch(n))
            if not captures:raise ValueError("no observation dump")
            def read(n):
                if z.read(n+".exit-code.txt").strip()!=b"0":raise ValueError("failed dumpsys capture")
                return fields(z.read(n).decode())
            base,state=read(before)
            assert base and state["isForeground"]=="true" and state["startRequested"]=="true" and state["activeRegistry"]=={"numActive":1,"appOnTop":False}
            rows=[]
            for n in captures:
                tok,entry=read(n)
                rows.append({"entry":n.removeprefix(prefix),"sameServiceRecord":tok==base, "serviceRecordPresent":tok is not None,**entry})
            lifecycle=json.loads(z.read(prefix+"race-result.json"))
            assert lifecycle["outcome"]=="automatic-restart-denied"
            out[name]={"before":state,"snapshotsUnordered":rows,"outcome":lifecycle["outcome"]}
    return out
if __name__=="__main__":
    assert sorted(Path(p).stem for p in sys.argv[1:])==sorted(EXPECTED)
    result={Path(p).stem:archive(Path(p)) for p in sys.argv[1:]}
    state=result["16720772752"]["no-interleaved-helper"]["snapshotsUnordered"]
    assert sum(r.get("isForeground")=="true" and r.get("processAttached") is False and
               r["sameServiceRecord"] and r["activeRegistry"]=={"numActive":1,"appOnTop":False}
               and r["pendingUpdateUptimeMs"]==[63967] for r in state)==2
    assert sum(r.get("isForeground")=="false" and r.get("processAttached") is False and
               r["sameServiceRecord"] and r["activeRegistry"] is None and
               r.get("mAllowStart_noBinding")=="DENIED" 
               for arm in result.values() for a in arm.values() for r in a["snapshotsUnordered"])==4
    print(json.dumps(result,indent=2,sort_keys=True))
