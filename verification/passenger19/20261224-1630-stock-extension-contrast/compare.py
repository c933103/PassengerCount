#!/usr/bin/env python3
"""Extract matched stock-image outcome from the original immutable hosted archives."""
import hashlib,json,re,sys,zipfile
from pathlib import Path
EXPECTED={
 '17782924893.zip':'1df3c724d4c5e9cd263fc4ccccb443ef97cf968ff53bcedc053a97d53a959094',
 '17783551837.zip':'7cb8485852d70416992cdfe56258a08b1d6d9320b707d7dc6f2d1538432bfe85'
}
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for buf in iter(lambda:f.read(1<<20),b''):h.update(buf)
 return h.hexdigest()
def one(p):
 digest=file_sha(p)
 assert digest==EXPECTED[p.name]
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  members=z.namelist()
  read_json=lambda n:json.loads(z.read(n))
  receipts={name:read_json(name) for name in ('extension-guest-identity.json','image-contrast-identity.json','race-result.json','service-only-race/race-result.json')}
  static=next(n for n in members if n.startswith('framework-static') and n.endswith('/receipt.json'))
  r=read_json(static)
  prefix=static.removesuffix('receipt.json')
  archive=z.read(prefix+r['archive']['file'])
  assert sha(archive)==r['archive']['sha256']==r['deviceHashBefore']==r['deviceHashAfter']
  dex=[]
  with zipfile.ZipFile(__import__('io').BytesIO(archive)) as jar:
   for d in r['dexFiles']:
    dd=jar.read(d['entry']);assert sha(dd)==d['sha256']
    dex.append({'entry':d['entry'],'sha256':sha(dd),'bytes':len(dd)})
  traces={}
  for label in ('race-result.json','service-only-race/race-result.json'):
   result=receipts[label];ev=result['evidence'];prefix2='service-only-race/' if label.startswith('service-only') else ''
   raw=z.read(prefix2+ev['log']['path']);services=z.read(prefix2+ev['services']['path'])
   assert sha(raw)==ev['log']['sha256'] and sha(services)==ev['services']['sha256']
   lines=raw.decode(errors='replace').splitlines()
   # Preserve only the synthetic app/trigger race period and relevant log entries.
   lo=result['lines']['marker']-1;hi=max(result['lines'].values())+8
   traces[label]=[{'index0':i,'line':l} for i,l in enumerate(lines[lo:hi],lo) if ('app.passengercount' in l or 'PassengerTrack' in l or 'RestartRace' in l)]
  return dict(artifact=p.name,sha256=digest,memberCount=len(members),source=z.read('source.txt').decode().splitlines(),
   APKsha256=[x.split()[0] for x in z.read('apk-sha256.txt').decode().splitlines()],
   pageSize=int(z.read('device-page-size.txt')),exitCode=int(z.read('exit-code.txt')),
   baselineResult=z.read('result.txt').decode().strip(),serviceOnlyResult=z.read('service-only-race/race-result.txt').decode().strip(),
   servicesJar={'sha256':sha(archive),'bytes':len(archive),'dex':dex},
   actualReceipts=receipts,traces=traces)
rows=[one(Path(p)) for p in sys.argv[1:]]
assert len(rows)==2
assert rows[0]['source']==rows[1]['source'] and rows[0]['APKsha256']==rows[1]['APKsha256']
assert rows[0]['servicesJar']==rows[1]['servicesJar']
assert all(x['exitCode']==1 and x['actualReceipts']['race-result.json']['outcome']=='automatic-restart-denied' and x['actualReceipts']['service-only-race/race-result.json']['outcome']=='foreground-restored' for x in rows)
print(json.dumps({'rows':rows,'conclusion':'Distinct package revisions/fingerprints and SDK extension metadata; same exact services.jar and DEX contents. Both reproduce full restart denial; both service-only samples foreground restored. No original gate success or evidence of a later framework change.'},indent=2))
