import hashlib, json, pathlib, re, subprocess, sys
root=pathlib.Path(sys.argv[1])
decoder=pathlib.Path(__file__).with_name('analyze-first-plan.py')
rows=[]
for lane, d in [('triggered',root),('no-trigger',root/'no-trigger-control')]:
    log=d/'logcat-final.txt'
    if not log.exists() or log.stat().st_size > 32*1024*1024:
        rows.append(dict(lane=lane,status='unverified',reason='missing or oversized final log')); continue
    b=log.read_bytes()
    markers=re.findall(rb'PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-(race|split|valid) pid=(\d+)(?=\s|$)',b)
    if len(markers)!=1:
        rows.append(dict(lane=lane,status='unverified',reason='missing or ambiguous death marker')); continue
    k,pid=(v.decode() for v in markers[0])
    r=subprocess.run([sys.executable,str(decoder),str(log),pid,'--kind',k],
                     stdout=subprocess.PIPE,check=False,text=True)
    rows.append(dict(lane=lane,fixture=k,oldPid=int(pid),logSha256=hashlib.sha256(b).hexdigest(),
                     **json.loads(r.stdout)))
print(json.dumps(dict(evidence='custom AOSP diagnostic, not acceptance',results=rows),indent=2))
if len(rows)!=2 or not all(x['status']=='replayed' for x in rows): sys.exit(2)
