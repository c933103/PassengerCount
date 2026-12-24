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
# EventLogTags.logtags: UID state rows carry one UID; process-start/died
# carry the exact process name. Avoid unrelated packages and other user IDs.
UID_TAGS={'am_uid_running','am_uid_active','am_uid_idle','am_uid_stopped','am_uid_state_changed'}
PROC_TAGS={'am_proc_start','am_proc_died'}
PACKAGE='app.passengercount'
EVENT_LINE=re.compile(r'^\s*(\d+(?:\.\d+)?)\s+(\d+)\s+(\d+)\s+[A-Z]\s+(\w+):\s*(.*?)\s*$')
def lifecycle_filter(text,uid):
    records=[]
    for line in text.splitlines():
        m=EVENT_LINE.match(line)
        if not m:continue
        wall,pid,tid,tag,payload=m.groups(); args=[x.strip() for x in (payload[1:-1] if payload.startswith('[') and payload.endswith(']') else payload).split(',')]
        if tag in UID_TAGS:
            if not args or args[0]!=str(uid):continue
        elif tag in PROC_TAGS:
            idx=3 if tag=='am_proc_start' else 2
            if len(args)<=idx or args[0]!='0' or not (args[idx]==PACKAGE or args[idx]==PACKAGE+':tracking'):continue
            if tag=='am_proc_start' and args[2]!=str(uid):continue
        else:continue
        records.append({'epoch':wall,'pid':int(pid),'tid':int(tid),'tag':tag,'args':args})
    return records

def thread_filter(text,pid):
    rows=[]
    for line in text.splitlines():
        fields=line.strip().split(None,2)
        if len(fields)!=3 or not fields[0].isdigit() or not fields[1].isdigit():continue
        if int(fields[0])!=pid:continue
        rows.append({'pid':pid,'tid':int(fields[1]),'name':fields[2]})
    return rows

def thread_qualified(rows,pid):
    return len({r['name'] for r in rows})>1 and any(r['tid']==pid for r in rows)

def observe(mode,adb,serial,out):
    out.mkdir(parents=True,exist_ok=True)
    if serial!='emulator-5556':raise ValueError('unexpected disposable emulator serial')
    def run(args,stdin=None):
        if stdin is not None and args[0]=='shell':args=[args[0],'-T',*args[1:]]
        try:
            p=subprocess.run([adb,'-s',serial,*args],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=10)
            return p.returncode,p.stdout,p.stderr
        except subprocess.TimeoutExpired:
            return 124,b'',b'bounded ADB observation timed out'
        except OSError as err:return 127,b'',str(err).encode()
    receipt={}
    # Passive snapshots before and after the unchanged installed test.
    rc,b,e=run(['shell','pidof','system_server'])
    pids=b.decode(errors='replace').strip().split()
    if rc==0 and len(pids)==1 and pids[0].isdigit():
        pid=int(pids[0])
        # Android 15/16 toybox: NAME copies the parent cmdline; COMM is the
        # executable basename; CMD selects the actual /proc/TID/stat field 2.
        rc,b,e=run(['shell','ps','-T','-p',str(pid),'-o','PID,TID,CMD'])
        threads=thread_filter(b.decode(errors='replace'),pid)
        (out/('threads-'+mode+'.json')).write_text(json.dumps(threads,indent=2)+'\n')
        names={r['name'] for r in threads}
        receipt['threads']={'exit':rc,'pid':pid,'count':len(threads),'column':'CMD','distinctNames':len(names),'qualified':rc==0 and thread_qualified(threads,pid),'stderr':e.decode(errors='replace')}
    else:receipt['threads']={'exit':rc,'count':0,'stderr':e.decode(errors='replace')}
    for op in ('RUN_ANY_IN_BACKGROUND','RUN_IN_BACKGROUND'):
        rc,b,e=run(['shell','cmd','appops','get',PACKAGE,op])
        receipt[op]={'exit':rc,'stdout':b.decode(errors='replace'),'stderr':e.decode(errors='replace')}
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
                uids={r.get('uid') for r in rows if r.get('state')==1 and r.get('uid',-1)>=10000}
                if len(uids)==1:
                    uid=next(iter(uids))
                    tags=sorted(UID_TAGS|PROC_TAGS)
                    rc,bb,ee=run(['logcat','-b','events','-d','-v','epoch',*[t+':I' for t in tags],'*:S'])
                    records=lifecycle_filter(bb.decode(errors='replace'),uid)
                    (out/'uid-events.json').write_text(json.dumps(records,indent=2)+'\n')
                    receipt['uidEvents']={'exit':rc,'uid':uid,'count':len(records),'stderr':ee.decode(errors='replace')}
                else:receipt['uidEvents']={'error':'no unique target UID in positive atom control'}
            except ValueError as err:receipt['parseError']=str(err)
    finally:
        rc,b,e=run(['shell','cmd','stats','config','remove',str(CONFIG)])
        receipt['remove']={'exit':rc,'stdout':b.decode(errors='replace'),'stderr':e.decode(errors='replace')}
        (out/'finish.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return 0 if receipt.get('positiveControl') and receipt['remove']['exit']==0 else 2
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=['start','finish']);p.add_argument('--adb',required=True);p.add_argument('--serial',required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args()
    raise SystemExit(observe(a.mode,a.adb,a.serial,a.out))
