import hashlib,json,statistics as st,zipfile,re,sys
from pathlib import Path
base=Path(sys.argv[1] if len(sys.argv)>1 else ".")
manifest=json.loads((base/"manifest.json").read_text())
zips={}
for a in manifest:
 p=base/(str(a["id"])+".zip")
 assert p.stat().st_size==a["size"]
 assert hashlib.sha256(p.read_bytes()).hexdigest()==a["digest"].split(":")[1]
 z=zipfile.ZipFile(p); assert z.testzip() is None
 zips[a["id"]]=z
def js(z,name): return json.loads(z.read(name))
def txt(z,name): return z.read(name).decode("utf-8",errors="replace")
def sha(z,name):return hashlib.sha256(z.read(name)).hexdigest()
def med(x):return st.median(x) if x else None
pair=zips[17697256802];apphash=sha(pair,"PassengerCount.apk");testhash=sha(pair,"lifecycle-tests/PassengerCount-lifecycle-tests.apk")
passenger=[]
for id in [17697671674,17697410705,17696699542,17697875326]:
 z=zips[id];pairhash=[l.split()[0] for l in txt(z,"apk-sha256.txt").splitlines()]
 assert pairhash==[apphash,testhash]
 log=txt(z,"logcat-final.txt");lines=log.splitlines(); memory=js(z,"memory-contrast-identity.json")
 reports={}
 for n in ["basics.txt","ipc-basics.txt","recover-denied.txt","verify-denied.txt","result.txt","service-only-race/race-result.txt"]:
  if n in z.namelist():
   reports[n]=[l for l in txt(z,n).splitlines() if "INSTRUMENTATION_RESULT:" in l or l.startswith(("PASS:","FAIL:"))]
 selected=[]
 for l in lines:
  # Keep timestamp, PID and exact event content, but never embed app storage paths or raw logs.
  if "Fatal signal 11" in l and ("rcount:tracking" in l or "CrRendererMain" in l):selected.append(l)
  if "F DEBUG" in l and ("pid: 3272, tid:" in l or "pid: 3031, tid:" in l or "Abort message:" in l and "Render process" in l):selected.append(l)
  if "F chromium:" in l and "Render process" in l: selected.append(l)
  if "F DEBUG" in l and "#00 pc" in l and "libmonochrome_64.so" in l:
   selected.append(re.sub(r"/data/app/[^ ]+!libmonochrome_64.so","[TrichromeLibrary.apk]!libmonochrome_64.so",l))
  if "lowmemorykiller: Kill 'app.passengercount" in l: selected.append(l)
 race={}
 for k in ["race-result.json","service-only-race/race-result.json"]:
  if k in z.namelist():
   rr=js(z,k);race[k]={a:b for a,b in rr.items() if a!="evidence"}
 passenger.append(dict(id=id,image=js(z,"image-contrast-identity.json"),memory=memory,pageSize=int(txt(z,"device-page-size.txt").strip()),exitCode=int(txt(z,"exit-code.txt").strip()),appHash=apphash,testHash=testhash,lowMemoryKillLines=sum("lowmemorykiller: Kill " in l for l in lines),reports=reports,crashLines=selected,race=race,finalLogSha256=sha(z,"logcat-final.txt")))

(base/"passenger.json").write_text(json.dumps(passenger,indent=2)+"\n")
