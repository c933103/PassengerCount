import re,json,zipfile,hashlib,pathlib
root=pathlib.Path('passenger19-1800')
targets=[
'com.android.server.am.ActiveServices.updateForegroundApps:',
'com.android.server.am.ActiveServices.isForegroundServiceAllowedInBackgroundRestricted:',
'com.android.server.am.ActiveServices.stopAllForegroundServicesLocked:',
'com.android.server.am.ActiveServices.setServiceForegroundInnerLocked:',
'com.android.server.am.ActiveServices.resetFgsRestrictionLocked:',
'com.android.server.am.ActiveServices.requestUpdateActiveForegroundAppsLocked:',
'com.android.server.am.ActiveServices.setFgsRestrictionLocked:',
'com.android.server.am.ActiveServices.killServicesLocked:',
'com.android.server.am.ActiveServices.scheduleServiceRestartLocked:',
'com.android.server.am.ServiceRecord.clearFgsAllowStart:',
'com.android.server.am.ServiceRecord.clearFgsAllowWiu:',
'com.android.server.am.ServiceRecord.setProcess:',
'com.android.server.am.ActiveServices$ServiceMap.handleMessage:',
]
found={}
for id in ('17690634203','17691820890'):
 methods={}; target=None
 with zipfile.ZipFile(root/'artifacts'/(id+'.zip')) as z:
  n=next(n for n in z.namelist() if n.endswith('classes.dex-dexdump.stdout') and 'framework-static' in n)
  rec=json.loads(z.read(n.rsplit('/',1)[0]+'/receipt.json'))
  expect=next(c['stdout']['sha256'] for c in rec['commands'] if c['stdout']['file']==n.split('/')[-1])
  h=hashlib.sha256()
  with z.open(n) as f:
   for line in f:
    h.update(line)
    if b'|[' in line:
     target=None
     method=line.split(b'|[',1)[1].split(b'] ',1)[-1].decode(errors='replace').strip()
     if any(method.startswith(t) for t in targets):
      target=method
      assert target not in methods
      methods[target]=[]
    elif target and b'|' in line:
     # Strip absolute file address and raw hex; keep operand symbols, relative branch targets.
     instruction=line.split(b'|',1)[1].decode(errors='replace').strip()
     if re.match(r'^[0-9a-fA-F]{4}:',instruction):
      methods[target].append(instruction)
  assert h.hexdigest()==expect
  found[id]={'dex_sha256':expect,'methods':methods}
keys=set(found['17690634203']['methods']);assert keys==set(found['17691820890']['methods'])
print('method count',len(keys))
for k in sorted(keys):
 a=found['17690634203']['methods'][k];b=found['17691820890']['methods'][k]
 print(k,len(a),len(b),a==b)
result={k:{'identical':found['17690634203']['methods'][k]==found['17691820890']['methods'][k],'instructions':len(found['17690634203']['methods'][k]),'google_sha256':hashlib.sha256('\n'.join(found['17690634203']['methods'][k]).encode()).hexdigest(),'aosp_sha256':hashlib.sha256('\n'.join(found['17691820890']['methods'][k]).encode()).hexdigest()} for k in sorted(keys)}
(root/'method-comparison.json').write_text(json.dumps(result,indent=2)+'\n')
(root/'method-instructions.json').write_text(json.dumps(found,indent=2)+'\n')
