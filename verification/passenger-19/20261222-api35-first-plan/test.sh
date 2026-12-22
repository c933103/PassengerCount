#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
git apply --check --unsafe-paths -p8 aosp-api35-r1-first-plan.patch
work="$(mktemp -d)"; trap 'rm -rf "$work"' EXIT
cp ActiveServices.java instrument.py make-fixture.py analyze-first-plan.py "$work/"
python3 instrument.py ActiveServices.java > "$work/regenerated.patch"
cmp aosp-api35-r1-first-plan.patch "$work/regenerated.patch"
bash -n exact-pr/android-restart-race.sh
bash -n exact-pr/test-android-installed.sh
cd "$work"
patch --silent -o PatchedActiveServices.java ActiveServices.java < regenerated.patch
python3 make-fixture.py > Fixture.java
python3 - <<'PY'
import json, pathlib, subprocess,sys
expected=[('replayed',1000,1000,1000),('replayed',20000,20000,1000),
 ('replayed',20000,1000,20000),('replayed',1000,1000,1000),
 ('fixed-delay-backoff-disabled',1000,None,None),('unverified',None,None,None),
 ('replayed',35000,1000,35000),('unverified',None,None,None),('replayed',30000,30000,1000)]
def check(raw,pid):
    pathlib.Path('logcat.txt').write_text(raw)
    result=subprocess.run([sys.executable,'analyze-first-plan.py','logcat.txt',pid],capture_output=True,text=True)
    assert result.returncode in (0,2),result
    d=json.loads(result.stdout)
    assert (result.returncode==2)==(d['status']=='unverified')
    return tuple(d.get(k) for k in ('status','plannedDelayMs','ifNoPendingMs','ifNoMemoryExtraMs'))
for i,want in enumerate(expected):
    trace=subprocess.check_output(['java','Fixture.java',str(i)],text=True)
    if i==1: sample=trace
    assert check(trace,'120')==want,(i,want)
    print(f'case {i}: {want}')
r=sample.splitlines()
for raw,pid in [(sample,'121'),(sample.replace('in 20000ms','in 1000ms'),'120'),
 ('\n'.join([r[0],r[1],r[2],r[2],r[3]]),'120'),
 (sample.replace('next=120000','next=130000').replace('in 20000ms','in 30000ms'),'120'),
 (sample.replace('app.passengercount:tracking','wrongprocess'),'120')]:
    assert check(raw,pid)==('unverified',None,None,None)
print('PASS: 9 extracted Java scheduler parity cases and 5 malformed-trace rejection controls')
PY
