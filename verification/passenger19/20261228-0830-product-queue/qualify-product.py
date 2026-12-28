#!/usr/bin/env python3
"""Qualify the product diagnostic observation; no original gate substitution."""
import sys,json,re,hashlib,datetime,importlib.util
from pathlib import Path
path=Path(__file__).resolve().parent.parent/'20261228-0800-restart-queue'/'qualify.py'
spec=importlib.util.spec_from_file_location('queue_spacing',path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
m.T='app.passengercount/.'
def timestamp(line):return datetime.datetime.strptime("2000-"+line[:18],"%Y-%m-%d %H:%M:%S.%f")
def sha(data):return hashlib.sha256(data).hexdigest()
def qualify(root,preseed,competition):
    d=root/('preseed-control' if preseed else '')/('queue-'+str(competition))
    ans={'preseed':preseed,'competition':competition,'qualified':False}
    try:
        read=lambda n:(d/n).read_bytes()
        outcome=json.loads(read('race-result.json'))
        ans['outcome']=outcome['outcome']
        ans['originalExit']=read('exit-code.txt').decode().strip()
        assert outcome['interleaved'] and outcome['oldPid']!=outcome['newPid']
        for k in ('log','services'):
            e=outcome['evidence'][k];raw=read(e['path']);assert len(raw)==e['bytes'] and sha(raw)==e['sha256']
        ids=json.loads(read('queue-uid-proof.json'));target=ids['app.passengercount']
        assert len(set(ids.values()))==3
        assert read('race-absent-pids.exit-code.txt').strip()==b'1' and not read('race-absent-pids.txt') and not read('race-absent-pids.stderr')
        before=read('race-before-services.txt').decode()
        helper=re.search(r'(?m)^\s*#\d+: app\.passengercount\.tests\n\s*mNumActive=(\d+)(?:\s|$)',before)
        assert helper is None if not preseed else helper and helper[1]=='1'
        live=read('logcat-live.txt').decode()
        previous='PassengerJournalTest: PCIT_QUEUE_PREDEATH pid='+outcome['oldPid']
        assert live.count(previous)==1
        ans['queue']=m.classify(live,competition==1)
        events=read('queue-final-events.txt').decode()
        old,new=outcome['oldPid'],outcome['newPid']
        dp=[timestamp(l) for l in events.splitlines() if re.search(r'am_proc_died: \[0,'+old+r',app\.passengercount:tracking,',l)]
        np=[timestamp(l) for l in events.splitlines() if re.search(r'am_proc_start: \[0,'+new+','+str(target)+r',app\.passengercount:tracking,',l)]
        stops=[timestamp(l) for l in events.splitlines() if re.search(r'am_uid_stopped:\s*'+str(target)+r'\s*$',l)]
        helper_events=[timestamp(l) for l in live.splitlines() if 'PassengerRaceTrigger: RACE_TRIGGER_FOREGROUND' in l]
        assert len(dp)==len(np)==len(helper_events)==1 and dp[0]<helper_events[0]<np[0]
        assert any(dp[0]<=t<helper_events[0] for t in stops)
        ans['absenceMs']=(np[0]-dp[0]).total_seconds()*1000
        ans['helperOffsetMs']=(helper_events[0]-dp[0]).total_seconds()*1000
        ans['foreignFgEntries']=[l for l in events.splitlines() if 'am_foreground_service_start:' in l and 'app.passengercount/' not in l and 'app.passengercount.tests/' not in l and dp[0]<timestamp(l)<np[0]]
        ans['targetStopOffsetsMs']=[(timestamp(l)-dp[0]).total_seconds()*1000 for l in events.splitlines() if 'am_foreground_service_stop:' in l and 'app.passengercount/.TrackService' in l and dp[0]<=timestamp(l)<np[0]]
        assert ans['queue']['qualified'] and not ans['foreignFgEntries']
        ans['receiptHashes']={n:sha(read(n)) for n in ('apk-sha256.txt','queue.sha256','source.txt','queue-diagnostic-test-source.txt','device-fingerprint.txt')}
        if outcome['outcome']=='foreground-restored':
            gps=json.loads(read('pre-attach-gps-receipt.json'))
            ans['gps']=gps
            assert gps['status']=='verified-diagnostic-pre-reattachment-durable-gps' and gps['tokenProofMatchesOld'] is True and str(gps['replacementPid'])==new
        elif outcome['outcome']=='automatic-restart-denied':
            assert ans['originalExit']!='0'
        else:raise ValueError("unexpected original outcome")
        ans['qualified']=True
    except (OSError,ValueError,KeyError,TypeError,AssertionError) as e:ans['error']=str(e) or type(e).__name__
    return ans
if __name__=="__main__":
    root=Path(sys.argv[1]);rows=[qualify(root,h,c) for h in (0,1) for c in (0,1)]
    all_qualified=all(r['qualified'] for r in rows)
    same=all_qualified and all(r['receiptHashes']==rows[0]['receiptHashes'] for r in rows)
    result={'scope':'diagnostic-only; original exit and actual telemetry retained','arms':rows,'qualified':bool(same)}
    (root/'product-queue-contrast.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    raise SystemExit(0 if same else 2)
