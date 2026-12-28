import json,re,sys
from pathlib import Path
root=Path(sys.argv[1]); packages=("app.passengercount","app.passengercount.tests","app.passengercount.queuefixture")
if len(sys.argv)==2:
    ids={}
    for pkg in packages:
        # The package list substring match for app.passengercount includes other fixtures;
        # require exactly one full-name match, not a prefix or the first listed UID.
        ms=re.findall(r"(?m)^package:"+re.escape(pkg)+r" uid:(\d+)\s*$",(root/("uid-"+pkg+".txt")).read_text())
        assert len(ms)==1,pkg
        ids[pkg]=int(ms[0])
    assert len(set(ids.values()))==3
    (root/'queue-uid-proof.json').write_text(json.dumps(ids,indent=2)+"\n")
else:
    s=(root/'queue-before-kill.txt').read_text()
    assert re.search(r'ServiceRecord\{[^\n]*app\.passengercount\.queuefixture/\.QueueService',s)
    assert 'startRequested=true' in s and 'isForeground=true' not in s
    assert re.fullmatch(r'[1-9]\d*\s*',(root/'queue-pid.txt').read_text())
