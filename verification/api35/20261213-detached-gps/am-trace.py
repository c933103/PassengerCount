"""Retain only PassengerCount's service records from the owned emulator trace."""
import json
import re
import sys
from pathlib import Path

TARGET = re.compile(r'\bapp\.passengercount/\.(?:TrackService)\b')
STAMP = re.compile(r'\s(\d+\.\d+):\s+(?:tracing_mark_write|trace_marker):')
RING = re.compile(r'entries-in-buffer/entries-written:\s*(\d+)/(\d+)')


def summarize(start, stop, raw):
    ring = RING.search(raw)
    lines = [line for line in raw.splitlines() if TARGET.search(line) and STAMP.search(line)]
    events = [
        {"timeAtraceSeconds": STAMP.search(line).group(1),
         "stopForeground": "stopForeground():" in line, "line": line.strip()}
        for line in lines
    ]
    count = written = None
    if ring:
        count, written = map(int, ring.groups())
    complete = start == stop == 0 and count is not None and 0 < count == written
    return {"startExit": start, "stopExit": stop, "bufferEntries": count,
            "totalEntries": written, "ringComplete": complete,
            "stopForegroundSeen": any(e["stopForeground"] for e in events),
            "targetEvents": events,
            "inferenceLimit": "Trace-only; no caller, application outcome or cross-clock ordering inferred."}


if __name__ == "__main__":
    root, raw = map(Path, sys.argv[1:])
    print(json.dumps(summarize(int((root / "start.exit-code").read_text()),
                               int((root / "stop.exit-code").read_text()),
                               raw.read_text(errors="replace")), indent=2))
