from __future__ import annotations
import hashlib, json, re, sys, zipfile
from pathlib import Path

HASHES=('b4a10aa699e9d12d0351c20675948c53ce2f002c5e130e5a06230fd37f464586','27bc859f630151eef7102fff5726174804471e7d1b79feb92a4ccced098f3c29')
TARGET='app.passengercount/.TrackService'
ALLOW=('mAllowWiu_noBinding','mAllowWiu_inBindService','mAllowWiu_byBindings','mAllowStart_noBinding','mAllowStart_inBindService','mAllowStart_byBindings')
def sha(b): return hashlib.sha256(b).hexdigest()
def hashfile(path):
 with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def extract(data, allow_missing=False):
 text=data.decode()
 # Ignore secondary helpers and similarly prefixed service names. Read only Active
 # ServiceRecord entries in the diagnostic dumps; Restarting aliases aren't extra evidence.
 pattern=r'(?m)^  \* ServiceRecord\{([0-9a-f]+) u0 '+re.escape(TARGET)+r' c:app\.passengercount\}\s*$'
 found=list(re.finditer(pattern,text))
 if not found and allow_missing: return None
 if len(found)!=1: raise ValueError('Expected one active target record, got '+str(len(found)))
 start=found[0]
 block=re.split(r'(?m)^  \* |^  [A-Z][a-z]+ services|^  [A-Z][a-z]+ ServiceRecord',text[start.end():],maxsplit=1)[0]
 def field(key): return re.search(r'(?m)^    '+re.escape(key)+r'=([^\n]+)',block).group(1)
 def token(key): return re.search(r'\b'+re.escape(key)+r'=([^\s]+)',block).group(1)
 process=field('app')
 pid=None if process=='null' else int(re.search(r' (\d+):app\.passengercount:tracking/',process).group(1))
 return {'token':start.group(1),'pid':pid,'foreground':token('isForeground')=='true','foregroundId':int(token('foregroundId')),
         'foregroundType':token('types'),'startRequested':token('startRequested')=='true','lastStartId':int(token('lastStartId')),
         'allow':{k:field(k) for k in ALLOW}}
def member(z,key):
 b=z.read(key)
 return b,{'path':key,'sha256':sha(b),'bytes':len(b)}
def doc(z,key,allow_missing=False):
 b,h=member(z,key)
 return {'receipt':h,'state':extract(b,allow_missing)}
def ms(line):
 iso=line[:18].split()[1]
 h,m,s=iso.split(':')
 return int(h)*3_600_000+int(m)*60_000+int(s[:2])*1000+int(s[3:])
def check(z,prefix):
 raw, source=member(z,prefix+'race-result.json')
 r=json.loads(raw)
 log, rlog=member(z,prefix+r['evidence']['log']['path'])
 receipt={k:r[k] for k in ('oldPid','newPid','outcome','foreground')}
 # Reconfirm the exact controlling raw samples before using independently retained final log.
 assert rlog['sha256']==r['evidence']['log']['sha256']
 after=doc(z,prefix+r['evidence']['services']['path'],allow_missing=True)
 assert after['receipt']['sha256']==r['evidence']['services']['sha256']
 final, h=member(z,prefix+'logcat-final.txt')
 finals=final.decode(errors='strict').splitlines()
 schedule,start=None,None
 for l in finals:
    if f'Scheduling restart of crashed service {TARGET} in 10000ms for start-requested' in l:schedule=l
    if schedule and f"Start proc {r['newPid']}:app.passengercount:tracking" in l and 'for service' in l:
        start=l;break
 assert schedule and start
 between=finals[finals.index(schedule):finals.index(start)+1]
 cleanup=[l for l in between if 'Operation not started:' in l and 'pkg=app.passengercount(null) op=START_FOREGROUND' in l]
 delays=[int(re.search(r' in (\d+)ms for mem-pressure-event',l).group(1)) for l in between if f'Rescheduling restart of crashed service {TARGET}' in l and 'mem-pressure-event' in l]
 assert delays
 pre=doc(z,prefix+'race-before-services.txt')
 receipt.update(result=source,firstSelectedLog=rlog,log=h,pre=pre,after=after,
                scheduleToStartMs=ms(start)-ms(schedule),pressureRescheduleValuesMs=delays,
                startsAppOpsWarningBeforeReplacement=bool(cleanup))
 return receipt

if __name__=='__main__':
 assert len(sys.argv)==3
 for p,h in zip(sys.argv[1:],HASHES): assert hashfile(p)==h, Path(p).name
 p='no-trigger-control/'
 with zipfile.ZipFile(sys.argv[1]) as previous, zipfile.ZipFile(sys.argv[2]) as latest:
    old,old_control=check(previous,''),check(previous,p)
    new,new_control=check(latest,''),check(latest,p)
    absent=doc(latest,p+'race-observation.M9DCHE/services.txt')
    attached=doc(latest,p+'race-observation.YAeJRy/services.txt')
    absent_log,before_log=member(latest,p+'race-observation.M9DCHE/logcat.txt')
    absent_raw=json.loads(latest.read(p+'race-observation.M9DCHE/result.json'))
    assert absent_raw['evidence']['log']['sha256']==before_log['sha256']
    assert absent_raw['evidence']['services']['sha256']==absent['receipt']['sha256']
    assert b'pkg=app.passengercount(null) op=START_FOREGROUND' in absent_log
    assert b'Start proc 3975:app.passengercount:tracking' not in absent_log
 new_t=[new_control['pre']['state'],absent['state'],attached['state']]
 assert len({v['token'] for v in new_t})==1
 assert [v['pid'] for v in new_t]==[2852,None,3975]
 assert [v['foreground'] for v in new_t]==[True,False,False]
 assert [v['foregroundId'] for v in new_t]==[19,19,19]
 assert [v['lastStartId'] for v in new_t]==[1,1,2]
 assert all(v['startRequested'] for v in new_t)
 assert all(v=='DENIED' for s in new_t[1:] for v in s['allow'].values())
 assert new_t[0]['allow']['mAllowStart_noBinding']=='PROC_STATE_TOP'
 a,b=old_control['pre']['state'],old_control['after']['state']
 assert a['token']==b['token'] and a['foreground'] and b['foreground']
 assert b['pid']==3871 and b['lastStartId']==2
 assert b['allow']['mAllowStart_noBinding']=='PROC_STATE_TOP'
 assert all(x['startsAppOpsWarningBeforeReplacement'] for x in [old,new,new_control])
 assert not old_control['startsAppOpsWarningBeforeReplacement']
 assert abs(new['scheduleToStartMs']-old_control['scheduleToStartMs']) <= 20
 print(json.dumps(dict(oldTriggered=old,oldControl=old_control,newTriggered=new,newControl=new_control,
                       newControlBeforeReplacement=absent,newControlFirstAttached=attached,newControlBeforeReplacementLog=before_log),indent=2))
