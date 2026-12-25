import zipfile,pathlib,json,re,hashlib
root=pathlib.Path('project-0530')
z=zipfile.ZipFile(root/'17827178968.zip')
targets=['service-only-race/race-before-services.txt','service-only-race/race-observation.Vwkhjd/services.txt','service-only-race/race-observation.204Sps/services.txt','service-only-race/race-result.json','race-before-services.txt','race-observation.3lgOKW/services.txt','race-observation.43swxd/services.txt','race-result.json','result.txt','race-absent-pids.txt']
manifest={}
with zipfile.ZipFile(root/'passenger-api37-witness.zip','w',compression=zipfile.ZIP_DEFLATED) as o:
 def write(n,b):o.writestr(n,b);manifest[n]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
 for n in targets:write(n,z.read(n))
 for n in ['race-observation.43swxd','service-only-race/race-observation.204Sps']:
  r=json.loads(z.read(n+'/result.json')); data=z.read(n+'/logcat.txt')
  assert hashlib.sha256(data).hexdigest()==r['evidence']['log']['sha256']
  l=data.decode(errors='replace').splitlines()
  a=r['lines']['marker']-10;b=max(r['lines']['denied'],r['lines']['start'])+40
  write(n+'/logcat-selected-lines.txt',(''.join(f'{i}: {s}\n' for i,s in enumerate(l[a:b],a))).encode())
 lines=(root/'dex37/selected-disassembly.txt').read_text().splitlines()
 # Exact selected instruction excerpts; preserve disassembly offsets.
 parts=[]
 for a,b in [(14130,14164),(3732-8,3732+9),(18090-7,18090+12),(18890-23,18890+10),(21958,22004),(23705,23722)]:
  parts.extend(lines[a:b]+[''])
 # include two variants of predicate
 for i,l in enumerate(lines):
  if "name          : 'isForegroundServiceAllowedInBackgroundRestrictedLocked'" in l:
   end=next((j for j in range(i+1,min(i+100,len(lines))) if lines[j].startswith('    #')),min(i+100,len(lines)))
   parts.extend(lines[i:end]+[''])
 write('stock-dex37-selected-instructions.txt',('\n'.join(parts)+'\n').encode())
 write('manifest.json',json.dumps(manifest,indent=2).encode())
with zipfile.ZipFile(root/'passenger-api37-witness.zip') as o:
 assert o.testzip() is None
 for n,d in manifest.items():assert hashlib.sha256(o.read(n)).hexdigest()==d['sha256']
print('verified',len(manifest), 'members')
