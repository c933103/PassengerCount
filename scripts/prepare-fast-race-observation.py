#!/usr/bin/env python3
"""Diagnostic-only: reduce the pre-trigger logcat transfer, preserve all acceptance observations."""
import hashlib, pathlib, sys
def make(original, generated_runner, output):
    original,generated_runner,output=map(pathlib.Path,(original,generated_runner,output))
    raw=original.read_text()
    assert hashlib.sha1(b'blob '+str(len(raw.encode())).encode()+b'\0'+raw.encode()).hexdigest()=='f30b0be0c39cbb0e7417af57364b7236d0d97dfb'
    old='race_capture "$OUT/race-scheduling-logcat.txt" logcat -d -v threadtime'
    # The harness already runs an adb logcat stream before preparing the
    # fixture. Read that host stream instead of a new synchronous adb dump.
    # Never claim absence, scheduling, or a trigger from the stream alone.
    new="""if ! kill -0 "$LOG_PID" 2>/dev/null; then echo 'RACE_LIVE_LOG_STREAM_UNAVAILABLE'; return 2; fi
    if ! awk '$6 == "PassengerJournalTest:" || $6 == "ActivityManager:"' "$OUT/logcat-live.txt" > "$OUT/race-scheduling-logcat.txt" 2> "$OUT/race-scheduling-logcat.txt.stderr"; then
      echo 'RACE_LIVE_LOG_SNAPSHOT_FAILED'; return 2
    fi
    printf '0\\n' > "$OUT/race-scheduling-logcat.txt.exit-code.txt" """
    assert raw.count(old)==1
    candidate=raw.replace(old,new)
    before='if awk -v pid="$oldpid" -v process="$process" -v kind="$kind" \''
    after='if awk -v pid="$oldpid" -v process="$process" -v kind="$kind" -v ui="$ui_pid" \''
    assert candidate.count(before)==1
    candidate=candidate.replace(before,after)
    before='      END { exit !found }'
    after="""      index($0,"ActivityManager: Process app.passengercount (pid " ui ") has died:") { uiDeath=1 }
      END { exit !(found && (kind == "split" || process == "app.passengercount" || uiDeath)) }"""
    assert candidate.count(before)==1
    candidate=candidate.replace(before,after)
    output.write_text(candidate)
    runner=generated_runner.read_text()
    old_source='source "$ROOT/scripts/android-restart-race.sh"'
    assert runner.count(old_source)==2
    assert output.name=='android-restart-race.fast.generated.sh'
    runner=runner.replace(old_source,'source "$ROOT/scripts/'+output.name+'"')
    # Enable only the stock activity-manager category before the measured
    # sequence, not during the absence/trigger interval. Keep its outcome
    # separate from the original race classifier and stop before other dumps.
    marker='phase bootstrap\nif [[ "${PASSENGER_RESTART_RACE_ONLY:-0}" == 1 ]]; then'
    enable=r"""phase bootstrap
if [[ "${PASSENGER_RESTART_RACE_ONLY:-0}" == 1 ]]; then
  TRACE_AM_ATTEMPTED=1
  timeout 15s "$ADB" -s "$SERIAL" shell atrace --list_categories > "$OUT/atrace-am-categories.txt" 2> "$OUT/atrace-am-categories.stderr" || true
  if timeout 15s "$ADB" -s "$SERIAL" shell atrace --async_start -b 16384 am > "$OUT/atrace-am-start.txt" 2> "$OUT/atrace-am-start.stderr"; then
    printf '0\n' > "$OUT/atrace-am-start.exit-code.txt" || true
  else
    printf '%s\n' "$?" > "$OUT/atrace-am-start.exit-code.txt" || true
  fi"""
    assert runner.count(marker)==1
    runner=runner.replace(marker,enable)
    marker='  # On a bounded control timeout keep partials and go straight to owned-process'
    cleanup=r"""  # Atrace is a stock observation, not the original acceptance result.
  if [[ "${TRACE_AM_ATTEMPTED:-0}" == 1 && -n "$EMU_PID" && "$code" != 124 ]]; then
    if timeout 20s "$ADB" -s "$SERIAL" shell atrace --async_stop am > "$OUT/atrace-am.txt" 2> "$OUT/atrace-am.stderr"; then
      printf '0\n' > "$OUT/atrace-am.exit-code.txt" || true
    else
      printf '%s\n' "$?" > "$OUT/atrace-am.exit-code.txt" || true
    fi
  fi
  # On a bounded control timeout keep partials and go straight to owned-process"""
    assert runner.count(marker)==1
    runner=runner.replace(marker,cleanup)
    generated_runner.write_text(runner)
    print('Original gate unchanged; host-stream witness diagnostic files',hashlib.sha256(output.read_bytes()).hexdigest(),hashlib.sha256(generated_runner.read_bytes()).hexdigest())
if __name__=='__main__':make(*sys.argv[1:])
