#!/usr/bin/env python3
"""Observe stock guest FGS atom 60 and event-log reasons; diagnostic only."""
import argparse, json, pathlib, subprocess, re
SERVICE='app.passengercount/.TrackService'
CONFIG=19060101
METRIC=19060102
MATCH=19060103
SCHEMAS={'android-15.0.0_r1':{'atoms.proto':'20c61d1af55cda9ee974bb11de73a26cb00dabb2ad90870424258efa1c8a8d34','stats_log.proto':'8522df25e6eaf87cb81bea6acfe6326531132d9f6a27bf2245f153e9373f0398','statsd_config.proto':'39fee978c70060ddbe179dfb94ffccc0423016f6102c03f5d2042fcc67bc1a8a'}}
def vi(v):
    v &= (1<<64)-1
    out=bytearray()
    while v>=128: out.append((v&127)|128);v>>=7
    out.append(v)
    return bytes(out)
def num(f,v):return vi(f<<3)+vi(v)
def data(f,v):
    if isinstance(v,str):v=v.encode()
    return vi((f<<3)|2)+vi(len(v))+v
def read_vi(b,i):
    v=0
    for shift in range(0,70,7):
        if i>=len(b):raise ValueError('truncated varint')
        x=b[i];i+=1;v|=(x&127)<<shift
        if not x&128:return v,i
    raise ValueError('oversize varint')
def fields(b):
    i=0
    while i<len(b):
        tag,i=read_vi(b,i);f,w=tag>>3,tag&7
        if f==0:raise ValueError('zero field')
        if w==0:v,i=read_vi(b,i)
        elif w==2:
            l,i=read_vi(b,i)
            if l>len(b)-i:raise ValueError('truncated field')
            v=b[i:i+l];i+=l
        elif w in (1,5):
            l=8 if w==1 else 4
            if l>len(b)-i:raise ValueError('truncated fixed')
            v=b[i:i+l];i+=l
        else:raise ValueError('unsupported wire type')
        yield f,v
def vals(b,n):return [v for f,v in fields(b) if f==n]
def one(b,n,default=None):
    a=vals(b,n)
    if len(a)>1:raise ValueError('duplicate scalar')
    return a[0] if a else default
def config():
    # Exact service only; no raw unrelated atoms, no policy mutation.
    matcher=num(1,MATCH)+data(2,num(1,60)+data(2,num(1,2)+data(4,SERVICE)))
    return num(1,CONFIG)+data(2,num(1,METRIC)+num(2,MATCH))+data(7,matcher)+data(12,'AID_SYSTEM')+num(15,900)+num(16,0)
FIELDS={1:'uid',3:'state',4:'allowWiu',5:'reason',6:'targetSdk',7:'callingUid',8:'callerSdk',12:'durationMs',13:'startCount',16:'fgsTypes',17:'typeCheck',24:'serviceUidState',25:'serviceUidCapabilities',26:'callingUidState',27:'callingUidCapabilities',30:'wiuNoBinding',31:'wiuInBind',32:'wiuByBindings',33:'startNoBinding',34:'startInBind',35:'startByBindings',36:'startApi',37:'recalculated'}
def signed32(v):
    v &= 0xffffffff
    return v-(1<<32) if v & (1<<31) else v
def decode_atom(atom,ts):
    msg=one(atom,60)
    if msg is None or one(msg,2)!=SERVICE.encode():raise ValueError('unrelated atom or missing service identity')
    row={'elapsedNs':ts,'service':SERVICE}
    for n,k in FIELDS.items():
        v=one(msg,n)
        if v is not None:
            if not isinstance(v,int):raise ValueError('noninteger field '+k)
            row[k]=signed32(v)
    if not isinstance(ts,int) or ts<=0 or row.get('state') not in {1,2,3,4,5}:raise ValueError('bad timestamp/state')
    return row
def decode_report(blob):
    key=one(blob,1)
    if key is None or one(key,2)!=CONFIG:raise ValueError('unexpected config ID')
    rows=[]
    for report in vals(blob,2):
        for metric in vals(report,1):
            if one(metric,1)!=METRIC:raise ValueError('unexpected metric')
            for wrap in vals(metric,4):
                for item in vals(wrap,1):
                    direct=one(item,2); agg=one(item,4)
                    if (direct is None)==(agg is None):raise ValueError('bad event representation')
                    if direct is not None:rows.append(decode_atom(direct,one(item,1)))
                    else:
                        timestamps=[]
                        for x in vals(agg,2):
                            if isinstance(x,int):timestamps.append(x)
                            else:
                                i=0
                                while i<len(x):v,i=read_vi(x,i);timestamps.append(v)
                        for ts in timestamps:rows.append(decode_atom(one(agg,1),ts))
    return sorted(rows,key=lambda r:r['elapsedNs'])
def event_filter(s):
    return [line for line in s.splitlines() if SERVICE in line and re.search(r'\bam_foreground_service_(start|stop|denied|timed_out)\b',line)]
def observe(mode,adb,serial,out):
    out.mkdir(parents=True,exist_ok=True)
    if serial!='emulator-5556':raise ValueError('unexpected disposable emulator serial')
    def run(args,stdin=None):
        if stdin is not None and args[0]=='shell':args=[args[0],'-T',*args[1:]]
        p=subprocess.run([adb,'-s',serial,*args],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
        return p.returncode,p.stdout,p.stderr
    receipt={}
    if mode=='start':
        rc,b,e=run(['shell','device_config','get','activity_manager','fgs_atom_sample_rate'])
        receipt['sampleRate']={'exit':rc,'value':b.decode(errors='replace').strip()}
        rc,b,e=run(['shell','cmd','stats','config','update',str(CONFIG)],config())
        receipt['configUpdate']={'exit':rc,'stdout':b.decode(errors='replace'),'stderr':e.decode(errors='replace')}
        (out/'start.json').write_text(json.dumps(receipt,indent=2)+'\n')
        return rc
    try:
        rc,b,e=run(['logcat','-b','events','-d','-v','epoch','am_foreground_service_start:I','am_foreground_service_stop:I','am_foreground_service_denied:I','am_foreground_service_timed_out:I','*:S'])
        lines=event_filter(b.decode(errors='replace'));(out/'fgs-events.txt').write_text('\n'.join(lines)+'\n')
        receipt['eventLog']={'exit':rc,'targetRows':len(lines),'stderr':e.decode(errors='replace')}
        rc,b,e=run(['exec-out','cmd','stats','dump-report',str(CONFIG),'--proto'])
        receipt['dump']={'exit':rc,'bytes':len(b),'stderr':e.decode(errors='replace')}
        if rc==0:
            try:
                rows=decode_report(b)
                (out/'fgs-atoms.json').write_text(json.dumps(rows,indent=2)+'\n')
                receipt['atomRows']=len(rows)
                receipt['positiveControl']=any(r.get('state')==1 and r.get('startNoBinding',-1)>=0 for r in rows)
            except ValueError as err:receipt['parseError']=str(err)
    finally:
        rc,b,e=run(['shell','cmd','stats','config','remove',str(CONFIG)])
        receipt['remove']={'exit':rc,'stdout':b.decode(errors='replace'),'stderr':e.decode(errors='replace')}
        (out/'finish.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return 0 if receipt.get('positiveControl') and receipt['remove']['exit']==0 else 2
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['start','finish']);p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
    raise SystemExit(observe(a.mode,a.adb,a.serial,a.out))
