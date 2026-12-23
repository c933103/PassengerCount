#!/usr/bin/env python3
"""Independent read-back of official CI archives; no device interaction."""
from pathlib import Path
from datetime import datetime
import hashlib,json,re,zipfile,sys
ARTIFACTS = {
'17690634203': ('google-apis','4b34705ab5422a83f71c3c365c97676b450e7f2e1541f3b8f430f3bdc95fbae0'),
'17691820890': ('aosp-default','738eb7396088825ceb20b9277d695b161fc843b1cde40b1b1524ace9d1fd7ecf'),
'17690529455': ('google-play','d25e077f94c25dfa70ff12460c214887f88d6d70872e41d4be9f4473b5e6e370'),
'17690756969': ('google-apis-16k','3f8c669549543625569a37edcb4a16029823c42b301bd4cbb29e7eb3bece5302'),
'17690792527': ('shared-apks','c1c7592988ecc66fe20aa03f6958a943c76ceabef60f23910ee76d4c560bfb8c')}
APP='da12d4c57dc270d3e6c15f44c49b317dae5ee71faa82b272fcd47686b723f4b4'
TEST='5a9bb31d5817ed4cb0128a07fc66c823332623804eb854a288cea23008a8125b'
def sha(b):return hashlib.sha256(b).hexdigest()
def millis(line):return int(datetime.strptime(line[:18],'%m-%d %H:%M:%S.%f').timestamp()*1000)
def extract_service(raw):
 lines=raw.decode(errors='replace').splitlines()
 rows=[]
 for i,l in enumerate(lines):
  if 'ServiceRecord{' in l and '/.TrackService ' in l:
   chunk=[l]
   for v in lines[i+1:]:
    if 'ServiceRecord{' in v:break
    chunk.append(v)
   rows.append(chunk)
 return rows
def read_race(z, prefix, arm):
 result=json.loads(z.read(prefix+'race-result.json'))
 lp=prefix+result['evidence']['log']['path']
 sp=prefix+result['evidence']['services']['path']
 log=z.read(lp); services=z.read(sp)
 assert sha(log)==result['evidence']['log']['sha256'] and len(log)==result['evidence']['log']['bytes']
 assert sha(services)==result['evidence']['services']['sha256'] and len(services)==result['evidence']['services']['bytes']
 lines=log.decode(errors='replace').splitlines()
 idx=result['lines']; assert result['interleaved']
 selected={k:{'line0':i,'text':lines[i]} for k,i in idx.items() if i>=0}
 assert 'Scheduling restart of crashed service app.passengercount/.TrackService in 1000ms' in selected['scheduled']['text']
 assert 'RACE_TRIGGER_FOREGROUND' in selected['promoted']['text']
 # Both positive and negative reached same initial delay, no target replan.
 later=[l for l in lines[idx['scheduled']+1:idx['start']] if 'Rescheduling restart of crashed service app.passengercount/.TrackService ' in l]
 assert not later
 before=z.read(prefix+'race-before-services.txt')
 b=extract_service(before);assert len(b)==1
 assert any('mAllowStart_noBinding=PROC_STATE_TOP' in l for l in b[0])
 assert any('isForeground=true' in l and 'types=0x00000008' in l for l in b[0])
 assert any('startForegroundCount=1' in l for l in b[0])
 uid=int(re.search(r'callingUid: (\d+)',next(l for l in b[0] if 'infoAllowStartForeground=' in l)).group(1))
 eventual=extract_service(services)
 events=[{'line0':i,'text':lines[i]} for i in range(max(idx['marker']-10,0),idx['start']) if
   re.search(r'Process app\.passengercount \(pid \d+\) has died:',lines[i]) or f'Drop pending events for gone uid {uid}' in lines[i]]
 if arm=='service-only':
  assert result['outcome']=='foreground-restored' and len(eventual)==1
  assert b[0][0].split('ServiceRecord{')[1].split()[0]==eventual[0][0].split('ServiceRecord{')[1].split()[0]
  assert any('mAllowStart_noBinding=PROC_STATE_TOP' in l for l in eventual[0])
  assert any('isForeground=true' in l for l in eventual[0])
  assert not events
 else:
  assert result['outcome']=='automatic-restart-denied' and not eventual
  assert any('Drop pending events for gone uid' in e['text'] for e in events)
  assert any('Process app.passengercount (pid' in e['text'] for e in events)
  assert 'mAllowStartForeground false' in selected['denied']['text']
  receipts=[{'line0':i,'text':lines[i]} for i in range(idx['denied'],min(idx['denied']+30,len(lines))) if 'Background tracking restart denied; interruption saved' in lines[i]]
  assert receipts
  selected['interruption_log']=receipts[0]
 return {'outcome':result['outcome'],'log_path':lp,'log_sha256':sha(log),
  'service_path':sp,'service_sha256':sha(services),'before_service_sha256':sha(before),
  'before': [l for l in b[0] if any(k in l for k in ('ServiceRecord{','mAllowStart_noBinding','mAllowWiu_noBinding','isForeground=','startForegroundCount=1','startRequested='))],
  'end': [l for block in eventual for l in block if any(k in l for k in ('ServiceRecord{','mAllowStart_noBinding','mAllowWiu_noBinding','isForeground='))],
  'lines':selected,'full_uid_death_events':events,'plan_ms':1000,
  'actual_schedule_to_recreation_ms':millis(selected['start']['text'])-millis(selected['scheduled']['text']),
  'trigger_after_schedule_ms':millis(selected['promoted']['text'])-millis(selected['scheduled']['text']),
  'target_replans_between_schedule_and_recreation':later}
def main(argv):
 root=Path(argv[1]);out=Path(argv[2]);results={}
 for id,(variant,digest) in ARTIFACTS.items():
  p=root/(id+'.zip')
  with p.open('rb') as f: assert hashlib.file_digest(f,'sha256').hexdigest()==digest
  with zipfile.ZipFile(p) as z:
   assert z.testzip() is None
   r={'artifact_id':int(id),'variant':variant,'sha256':digest,'bytes':p.stat().st_size,'members':len(z.namelist())}
   if variant=='shared-apks':
    assert sha(z.read('PassengerCount.apk'))==APP and sha(z.read('lifecycle-tests/PassengerCount-lifecycle-tests.apk'))==TEST
    r['app_sha256']=APP;r['test_sha256']=TEST
   else:
    r['image']=json.loads(z.read('image-contrast-identity.json'))
    r['pagesize']=int(z.read('device-page-size.txt'))
    r['fingerprint']=z.read('device-fingerprint.txt').decode().strip()
    assert APP in z.read('bootstrap.txt').decode()
    r['emulator_ram_log']=[l for l in z.read('emulator.txt').decode(errors='replace').splitlines() if 'Increasing RAM size' in l]
    if variant in ('google-apis','aosp-default'):
     r['service_only']=read_race(z,'service-only-race/','service-only')
     r['full']=read_race(z,'','full')
    elif variant=='google-play':
     lines=z.read('ipc-basics-ui-logcat.txt').decode(errors='replace').splitlines()
     matches=[{'line0':i,'text':l} for i,l in enumerate(lines) if 'Timed out: real visible UI Home finished native startup' in l]
     assert matches;r['ui_startup_failure']=matches[-1]
    else:
     lines=z.read('logcat-live.txt').decode(errors='replace').splitlines()
     kills=[{'line0':i,'text':l} for i,l in enumerate(lines) if 'lowmemorykiller: Kill \'app.passengercount' in l]
     assert kills
     error=[{'line0':i,'text':l} for i,l in enumerate(lines) if 'ActivityManager: java.lang.NullPointerException' in l and 'ProcessRecord.setActiveInstrumentation' in l]
     assert error and kills[-1]['line0']<error[-1]['line0'];r['target_lmk_kills']=kills;r['instrumentation_exception']=error[-1]
   results[id]=r
 out.write_text(json.dumps(results,indent=2)+'\n')
 print('5 official ZIP digests and CRCs, shared APK hashes, 4 identities, 4 matched observed race results and 2 distinct upstream failures verified')
if __name__=='__main__':main(sys.argv)
