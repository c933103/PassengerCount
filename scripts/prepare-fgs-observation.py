#!/usr/bin/env python3
"""Add only passive telemetry to a generated disposable stock harness."""
from pathlib import Path
import argparse
def render(s):
    def replace(a,b):
        nonlocal s
        if s.count(a)!=1:raise ValueError('anchor not unique: '+a)
        s=s.replace(a,b,1)
    replace('EMU_PID= GPS_PID= LOG_PID= PLATFORM_PREFLIGHT_READY=0','EMU_PID= GPS_PID= LOG_PID= PLATFORM_PREFLIGHT_READY=0\nFGS_OBSERVER_STARTED=0\nFGS_OBSERVER_OUT="$OUT/fgs-observer"')
    replace('  # On a bounded control timeout', '''  if [[ "$FGS_OBSERVER_STARTED" == 1 && -n "$EMU_PID" ]]; then
    python3 "$ROOT/scripts/fgs-observe.py" finish --adb "$ADB" --serial "$SERIAL" --out "$FGS_OBSERVER_OUT" || echo "FGS observer incomplete; original exit=$code retained" >&2
  fi
  # On a bounded control timeout''')
    replace('adb logcat -v threadtime > "$OUT/logcat-live.txt" 2>&1 & LOG_PID=$!', '''FGS_OBSERVER_STARTED=1
python3 "$ROOT/scripts/fgs-observe.py" start --adb "$ADB" --serial "$SERIAL" --out "$FGS_OBSERVER_OUT" || echo 'FGS observer start incomplete; original test continues' >&2
adb logcat -v threadtime > "$OUT/logcat-live.txt" 2>&1 & LOG_PID=$!''')
    return s
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('dest',type=Path);a=p.parse_args()
    with a.dest.open('x') as f:f.write(render(a.source.read_text()))
