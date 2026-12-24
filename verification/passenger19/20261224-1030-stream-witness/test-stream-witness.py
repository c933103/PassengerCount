import pathlib, subprocess, re, json, datetime
g=pathlib.Path('replay/android-restart-race.fast.generated.sh').read_text()
m=re.search(r"if awk -v pid=\"\$oldpid\" -v process=\"\$process\" -v kind=\"\$kind\" -v ui=\"\$ui_pid\" '(.*?)' \"\$OUT/race-scheduling-logcat.txt\"",g,re.S)
assert m
prog=m.group(1)
s=pathlib.Path('logcat-live.txt').read_text(errors='replace').splitlines()
keys=['SIGKILL_AFTER_DETACH prepare-race pid=3356','Process app.passengercount (pid 3225) has died:', 'Process app.passengercount:tracking (pid 3356) has died:', 'Scheduling restart of crashed service app.passengercount/.TrackService', 'Start proc 4326:app.passengercount:tracking']
idx=[next(i for i,x in enumerate(s) if k in x) for k in keys]
assert idx==sorted(idx)
prefix='\n'.join(s[:idx[3]+1])+'\n'
def filterlogs(text):
 return subprocess.run(['awk','$6 == "PassengerJournalTest:" || $6 == "ActivityManager:"'],input=text,text=True,stdout=subprocess.PIPE,check=True).stdout
def check(text,pid='3356',ui='3225',kind='race'):
 f=filterlogs(text)
 return subprocess.run(['awk','-v','pid='+pid,'-v','process=app.passengercount:tracking','-v','kind='+kind,'-v','ui='+ui,prog],input=f,text=True).returncode
rows=[
 ('before marker',check('\n'.join(s[:idx[0]])+'\n'),1),
 ('after UI death but before scheduling',check('\n'.join(s[:idx[3]])+'\n'),1),
 ('complete stream prefix before replacement',check(prefix),0),
 ('missing UI witness',check('\n'.join(x for x in s[:idx[3]+1] if keys[1] not in x)+'\n'),1),
 ('wrong old tracking PID',check(prefix,pid='3355'),1),
 ('wrong UI PID',check(prefix,ui='3224'),1),
 ('missing marker',check('\n'.join(x for x in s[:idx[3]+1] if keys[0] not in x)+'\n'),1),
 ('missing scheduling',check('\n'.join(x for x in s[:idx[3]+1] if keys[3] not in x)+'\n'),1),
 ('split ignores UI witness only',check(prefix.replace('prepare-race pid=3356','prepare-split pid=3356'),ui='3224',kind='split'),0)]
assert all(a==e for _,a,e in rows),rows
ts=lambda line: datetime.datetime.strptime(line[:18],'%m-%d %H:%M:%S.%f')
result={'scope':'Captured guest log content replay, not actual arrival or dispatch latency','rows':rows,'guestAvailableWindowMs':(ts(s[idx[4]])-ts(s[idx[3]])).total_seconds()*1000,'witnesses':[s[i] for i in idx],'streamPrefixBytes':len(prefix.encode()),'selectedBytes':len(filterlogs(prefix).encode())}
print(json.dumps(result,indent=2))
