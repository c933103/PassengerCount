import hashlib,json,zipfile, pathlib,subprocess, re
from datetime import datetime
ROOT=pathlib.Path(__file__).resolve().parent
expected=['5aec635c6e153bdd8869ccfae2934a0f7af795d2b156132bb9892beca096cdd5','7295c75eb9a812c02488179e10806ab80dae2e2c69c6eb601bc40a471644f4b4']
sha=lambda b:hashlib.sha256(b).hexdigest()
work=ROOT/'replayed'
work.mkdir()
control=work/'no-trigger-control';control.mkdir()
results=[]
metadata=['apk-sha256.txt','device-fingerprint.txt','device-page-size.txt','image-contrast-identity.json','memory-contrast-identity.json','source.txt','production-paths.txt','race-process-scope.txt','race-absent-pids.exit-code.txt','race-absent-pids.txt','race-absent-pids.stderr','race-trigger-slot.json','race-first-services-timing.json']
for i,h in enumerate(expected):
 p=ROOT.parent/'passenger19-0903'/f'arm-{i}.zip'; assert sha(p.read_bytes())==h
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  prefix='' if i==0 else 'no-trigger-control/'
  target=work if i==0 else control
  r=json.loads(z.read(prefix+'race-result.json'))
  for name in metadata:
   if prefix+name in z.namelist(): (target/name).write_bytes(z.read(prefix+name))
  for kind in ('log','services'):
   e=r['evidence'][kind];name=e['path']; assert '/' in name and '..' not in name
   raw=z.read(prefix+name);assert len(raw)==e['bytes'] and sha(raw)==e['sha256']
   for suffix in ('','.stderr','.exit-code.txt'):
    t=target/(name+suffix);t.parent.mkdir(parents=True,exist_ok=True); t.write_bytes(z.read(prefix+name+suffix))
  data=z.read(prefix+r['evidence']['log']['path']).decode(); lines=data.splitlines()
  stamps={}
  for name,index in r['lines'].items():
   if index>=0:
    record=lines[index];stamp=datetime.strptime(record[:18].strip(),'%m-%d %H:%M:%S.%f')
    stamps[name]=stamp
  receipt_name=next(n for n in z.namelist() if n.startswith(prefix+'framework-static.') and n.endswith('/receipt.json'))
  frame=json.loads(z.read(receipt_name)); archive=z.read(receipt_name.rsplit('/',1)[0]+'/services.jar')
  assert frame['hashAgreement'] and sha(archive)==frame['archive']['sha256']==frame['deviceHashBefore']==frame['deviceHashAfter']
  cmd=['node',str(ROOT/'analyze-android-restart-race.mjs'),str(target/r['evidence']['log']['path']),str(target/r['evidence']['services']['path']),r['oldPid'],'race','app.passengercount:tracking','--publish',str(target/'replay.json')]
  if i:cmd.append('--no-trigger-control')
  proc=subprocess.run(cmd,capture_output=True,text=True)
  assert proc.returncode==10,(proc.returncode,proc.stderr)
  replay=json.loads((target/'replay.json').read_text())
  for key in ['outcome','oldPid','newPid','foreground','lines','interleaved','cleanupDuringAbsence','triggerBeforeCleanup']:assert replay[key]==r[key],key
  results.append({'archive':h,'members':len(z.namelist()),'frameworkJar':sha(archive),'observed':{k:replay[k] for k in ['outcome','oldPid','newPid','foreground','interleaved','cleanupDuringAbsence','triggerBeforeCleanup']},'relativeMsFromDeath':{k:round((v-stamps['death']).total_seconds()*1000,3) for k,v in stamps.items()},'replay':replay})
for name in ['apk-sha256.txt','device-fingerprint.txt','device-page-size.txt','image-contrast-identity.json','memory-contrast-identity.json','source.txt','production-paths.txt']:assert (work/name).read_bytes()==(control/name).read_bytes(),name
assert results[0]['frameworkJar']==results[1]['frameworkJar']
assert results[1]['replay']['pairProvenance']['status']=='matching-exact-receipts'
assert results[1]['replay']['comparisonEligible']==False and results[1]['replay']['comparisonTiming']['status']=='unverified'
print(json.dumps({'scope':'offline replay of two immutable artifacts, no causal equivalence or acceptance','results':results},indent=2))
