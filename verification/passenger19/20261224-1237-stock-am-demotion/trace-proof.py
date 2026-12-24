import zipfile, hashlib, json, re, sys
from pathlib import Path
archive=Path(sys.argv[1]); mode=sys.argv[2]
z=zipfile.ZipFile(archive); assert z.testzip() is None
prefix='' if mode=='triggered' or 'atrace-am.txt' in z.namelist() else 'no-trigger-control/'
def read(name):return z.read(prefix+name)
def receipt(name):
 b=read(name);return {'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
a=read('atrace-am.txt');s=a.decode(errors='strict')
header=re.search(r'entries-in-buffer/entries-written:\s*(\d+)/(\d+)',s)
assert header and header[1]==header[2]
assert read('atrace-am-start.exit-code.txt').strip()==read('atrace-am.exit-code.txt').strip()==b'0'
assert read('race-absent-pids.exit-code.txt').strip()==b'1' and not read('race-absent-pids.txt') and not read('race-absent-pids.stderr')
events=[x.strip() for x in s.splitlines() if 'tracing_mark_write:' in x and 'app.passengercount' in x and any(t in x for t in ('startForeground()', 'stopForeground()', 'bringUpServiceLocked:', 'realStartServiceLocked:', 'act=app.passengercount.tests.TRIGGER','foregroundService|','H|'))]
r=json.loads(read('race-result.json'))
log=read(r['evidence']['log']['path'])
assert hashlib.sha256(log).hexdigest()==r['evidence']['log']['sha256']
lines=log.decode(errors='replace').splitlines()
d={'mode':mode,'archiveSha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
 'archiveBytes':archive.stat().st_size,'members':len(z.namelist()),'trace':receipt('atrace-am.txt'),
 'traceEntries':int(header[1]),'traceNativeStartExit':0,'traceNativeStopExit':0,
 'nativePidofExit':1,'nativePidofStdoutBytes':0,'nativePidofStderrBytes':0,
 'result':r,'traceEvents':events,'logExcerpts':{k:lines[v] for k,v in r['lines'].items() if isinstance(v,int) and 0<=v<len(lines)},
 'source':'https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-15.0.0_r1/services/core/java/com/android/server/am/ActiveServices.java',
 'limits':'Ftrace instant shows executed demotion branch, not exact caller stack or production remedy. Separate emulator timing and memory remain confounds.'}
Path(mode+'-proof.json').write_text(json.dumps(d,indent=2)+'\n')
print(mode,len(events),r['outcome'],r['oldPid'],r['newPid'])
