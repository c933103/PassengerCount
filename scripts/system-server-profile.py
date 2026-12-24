#!/usr/bin/env python3
"""Sample the stock system server only inside a disposable authorized diagnostic guest."""
import argparse,hashlib,json,os,re,subprocess,time
from pathlib import Path
def call(adb,serial,args,seconds=10):
    before=time.time_ns()
    try:
        p=subprocess.run([adb,'-s',serial,*args],capture_output=True,text=True,timeout=seconds)
        r={'exit':p.returncode,'stdout':p.stdout,'stderr':p.stderr}
    except subprocess.TimeoutExpired:r={'error':'timeout'}
    except OSError as e:r={'error':type(e).__name__}
    return dict(r,hostBeforeWallNs=before,hostAfterWallNs=time.time_ns())
def scope(a):
    assert os.environ.get('GITHUB_REPOSITORY')=='c933103/PassengerCount'
    assert os.environ.get('GITHUB_REF')=='refs/heads/diagnostic/passenger19-api35-image-contrast-20261223'
    assert os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_EVENT_NAME')=='push'
    assert os.environ.get('PASSENGER_SYSTEM_PROFILE')=='1' and os.environ.get('CI')=='true'
    assert a.serial=='emulator-5556'
    run=os.environ['GITHUB_RUN_ID']
    assert re.fullmatch('[0-9]+',run)
    return '/data/local/tmp/passenger19-system-'+run+'.trace'
def status(r):
    return r.get('exit')==0 and not re.search(r'Error:|Exception|Permission Denial|PROFILE FAILED',r.get('stdout','')+' '+r.get('stderr',''),re.I)
def save(p,d):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(d,indent=2)+'\n')
    tmp.replace(p)
def main(a):
    remote=scope(a);a.out.mkdir(parents=True,exist_ok=True);p=a.out/'receipt.json'
    cmd=lambda args,seconds=10:call(a.adb,a.serial,args,seconds)
    if a.mode=='start':
        if p.exists():raise RuntimeError('refusing to start profile twice')
        d={'scope':'sampling-only ordinary stock synthetic system-server diagnostics','path':remote,
           'sampleIntervalUs':1000,'clock':'wall','debuggable':cmd(['shell','getprop','ro.debuggable']),
           'buildType':cmd(['shell','getprop','ro.build.type']),'sdk':cmd(['shell','getprop','ro.build.version.sdk']),
           'pidof':cmd(['shell','pidof','system_server'])}
        save(p,d)
        pid=d['pidof'].get('stdout','').strip()
        if not all(status(d[k]) for k in ('debuggable','buildType','sdk','pidof')) or d['debuggable']['stdout'].strip()!='1' or d['buildType']['stdout'].strip()!='userdebug' or d['sdk']['stdout'].strip() not in ('35','36') or not re.fullmatch('[1-9][0-9]*',pid):
            d['outcome']='stock-userdebug-identity-not-qualified';save(p,d);return 2
        d['pid']=pid
        d['guestWallBefore']=cmd(['shell','date','+%s%N'])
        # Persist attempt before invocation; a timed-out command has unknown outcome.
        d['startPending']=True;save(p,d)
        d['start']=cmd(['shell','am','profile','start','--user','0','--sampling','1000','--clock-type','wall',pid,remote],8)
        d['startPending']=False
        d['guestWallAfter']=cmd(['shell','date','+%s%N'])
        d['outcome']='start-accepted' if status(d['start']) else ('start-outcome-unknown' if 'error' in d['start'] else 'start-denied-or-failed')
        save(p,d);return 0 if status(d['start']) else 2
    if not p.exists():return 0
    d=json.loads(p.read_text())
    assert d['path']==remote
    if d.get('outcome') not in ('start-accepted','start-outcome-unknown') and not d.get('startPending'):return 0
    if 'stop' in d:return 0
    current=cmd(['shell','pidof','system_server'])
    d['stopPidof']=current
    if not status(current) or current['stdout'].strip()!=d.get('pid'):
        d['outcome']='pid-changed-or-inaccessible';save(p,d);return 2
    d['guestWallStopBefore']=cmd(['shell','date','+%s%N'])
    d['stop']=cmd(['shell','am','profile','stop','--user','0',d['pid']],10);save(p,d)
    d['guestWallStopAfter']=cmd(['shell','date','+%s%N'])
    size=cmd(['shell','stat','-c','%s',remote])
    d['size']=size;n=size.get('stdout','').strip()
    if status(d['stop']) and status(size) and n.isdigit() and 0<int(n)<=16*1024*1024:
        target=a.out/'stock.trace'
        d['pull']=cmd(['pull',remote,str(target)],20)
        if status(d['pull']) and target.is_file() and target.stat().st_size==int(n):
            raw=target.read_bytes()
            d['trace']={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'magicPrefixHex':raw[:16].hex()}
            d['outcome']='trace-retrieved'
        else:d['outcome']='trace-pull-unqualified'
    else:d['outcome']='trace-not-retrieved'
    d['remove']=cmd(['shell','rm','-f',remote])
    save(p,d)
    return 0 if d['outcome']=='trace-retrieved' and status(d['remove']) else 2
if __name__=='__main__':
    q=argparse.ArgumentParser();q.add_argument('mode',choices=['start','stop']);q.add_argument('--adb',required=True);q.add_argument('--serial',required=True);q.add_argument('--out',type=Path,required=True)
    raise SystemExit(main(q.parse_args()))
