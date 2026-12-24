#!/usr/bin/env python3
"""Diagnostic-only: reduce the pre-trigger logcat transfer, preserve all acceptance observations."""
import hashlib, pathlib, sys
def make(original, generated_runner, output):
    original,generated_runner,output=map(pathlib.Path,(original,generated_runner,output))
    raw=original.read_text()
    assert hashlib.sha1(b'blob '+str(len(raw.encode())).encode()+b'\0'+raw.encode()).hexdigest()=='f30b0be0c39cbb0e7417af57364b7236d0d97dfb'
    old='race_capture "$OUT/race-scheduling-logcat.txt" logcat -d -v threadtime'
    new=old+" 'PassengerJournalTest:I' 'ActivityManager:I' '*:S'"
    assert raw.count(old)==1
    output.write_text(raw.replace(old,new))
    runner=generated_runner.read_text()
    old_source='source "$ROOT/scripts/android-restart-race.sh"'
    assert runner.count(old_source)==2
    assert output.name=='android-restart-race.fast.generated.sh'
    generated_runner.write_text(runner.replace(old_source,'source "$ROOT/scripts/'+output.name+'"'))
    print('Original gate unchanged; generated diagnostic files',hashlib.sha256(output.read_bytes()).hexdigest(),hashlib.sha256(generated_runner.read_bytes()).hexdigest())
if __name__=='__main__':make(*sys.argv[1:])
