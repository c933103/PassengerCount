import zipfile, pathlib, re, hashlib, json
out={}
for id in ('17690634203','17691820890'):
 with zipfile.ZipFile(pathlib.Path('passenger19-1800/artifacts')/(id+'.zip')) as z:
  recpath=next(n for n in z.namelist() if 'framework-static' in n and n.endswith('/receipt.json')); rec=json.loads(z.read(recpath))
  j=next(n for n in z.namelist() if 'framework-static' in n and n.endswith('/services.jar'))
  hash=hashlib.sha256(z.read(j)).hexdigest()
  calls=[]
  for p in z.namelist():
   if 'framework-static' not in p or not p.endswith('dexdump.stdout'):continue
   h=hashlib.sha256(); fn=None
   with z.open(p) as f:
    for line in f:
     h.update(line)
     if b'|[' in line:
      fn=line.split(b'|[',1)[1].decode(errors='replace').strip()
     if (b'|0' in line or b'|1' in line) and (b'.resetFgsRestrictionLocked:' in line or b'.clearFgsAllowStart:' in line or b'.clearFgsAllowWiu:' in line or (b'.mAllowStart_noBinding:' in line and b'iput' in line)):
      calls.append({'file':p.split('/')[-1],'method':fn,'instruction':line.decode(errors='replace').strip()})
   expect=next(c['stdout']['sha256'] for c in rec['commands'] if c['stdout']['file']==p.split('/')[-1]);assert h.hexdigest()==expect
  print(id,hash,len(calls),flush=True)
  out[id]={'services_jar_sha256':hash,'calls':calls}
pathlib.Path('passenger19-1800/dex-calls.json').write_text(json.dumps(out,indent=2)+'\n')
