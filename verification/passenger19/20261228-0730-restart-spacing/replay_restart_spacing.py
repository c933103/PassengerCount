"""Offline replay of two actual API35 Play hosted diagnostic traces.
Pass the original run 52207199832 artifact ZIP and output JSON. Baseline
Android 15 r1 ActivityManagerConstants defaults 1000ms minimum, 10000ms
spacing. This is a hypothesis discriminator, not exact Play binary proof.
"""
import argparse,datetime,hashlib,json,pathlib,re,zipfile
p=argparse.ArgumentParser();p.add_argument('archive',type=pathlib.Path);p.add_argument('out',type=pathlib.Path);a=p.parse_args()
sha=hashlib.file_digest(a.archive.open('rb'),'sha256').hexdigest()
assert sha=='e634f1c83e72d6d6abc2c1ec78e9cf09d507249ab68357306c8b3a5508a2fb68'
rx=re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3}).*ActivityManager: Scheduling restart of crashed service (\S+) in (\d+)ms for (\S+)')
target='app.passengercount/.TrackService'
def ms(s):return int(datetime.datetime.strptime('2026-'+s,'%Y-%m-%d %H:%M:%S.%f').replace(tzinfo=datetime.timezone.utc).timestamp()*1000+0.5)
def predict(now,prior,base=1000,spacing=10000):
 # AOSP when a competing scheduled service still exists in the queue.
 # This intentionally does not assert membership just from log scheduling.
 next_=now+base
 for time in sorted(prior):
  if time-spacing<=next_<time+spacing:next_=time+spacing
 return next_-now
assert predict(695,[1000])==10305
assert predict(20000,[1000])==1000
assert predict(695,[])==1000
assert predict(0,[1000],spacing=0)==1000
rows=[]
with zipfile.ZipFile(a.archive) as z:
 for arm,pre in [('new-entry',''),('preseed','preseed-control/')]:
  data=z.read(pre+'logcat-live.txt').decode(errors='strict');events=[]
  for line in data.splitlines():
   m=rx.match(line)
   if m:events.append(dict(timestamp=m[1],ms=ms(m[1]),service=m[2],delay=int(m[3]),reason=m[4]))
  t=[e for e in events if e['service']==target];assert len(t)==1,t
  t=t[0];recent=[e for e in events if e['service']!=target and e['ms']<t['ms'] and e['ms']+e['delay']>=t['ms']]
  ro=[]
  for n in z.namelist():
   if not n.startswith(pre+'race-observation.') or not n.endswith('/services.txt'):continue
   s=z.read(n).decode(errors='strict')
   for b in re.split(r'(?m)^  \* ',s)[1:]:
    header=b.splitlines()[0]
    if 'ServiceRecord{' not in header or target not in header:continue
    if not re.search(r'\bgetFgsAllowStart=',b):continue
    f=re.search(r'getFgsAllowStart=(\S+)',b);fg=re.search(r'isForeground=(\w+)',b);restart=re.search(r'nextRestartTime=(\S+)',b)
    ro.append(dict(file=n,header=header,allow=f[1],foreground=fg[1] if fg else None,nextRestartTime=restart[1] if restart else None))
  prediction=predict(t['ms'],[e['ms']+e['delay'] for e in recent])
  rows.append(dict(arm=arm,target={k:v for k,v in t.items() if k!='ms'},pending_candidates=[{k:v for k,v in e.items() if k!='ms'}|{'msBeforeTarget':t['ms']-e['ms']} for e in recent],predicted_delay_ms=prediction,observed_delay_ms=t['delay'],match=prediction==t['delay'],foreground_snapshots=ro))
assert len(rows[0]['pending_candidates'])==1,rows[0]
assert rows[0]['pending_candidates'][0]['msBeforeTarget']==695
assert rows[0]['observed_delay_ms']==10305 and rows[0]['match']
assert rows[1]['observed_delay_ms']==1000 and rows[1]['match']
a.out.write_text(json.dumps({'artifact_sha256':sha,'source_baseline':'android-15.0.0_r1, not exact installed Play build','rows':rows},indent=2)+'\n')
for row in rows:print(row['arm'],row['target'],row['pending_candidates'],row['predicted_delay_ms'],len(row['foreground_snapshots']))
