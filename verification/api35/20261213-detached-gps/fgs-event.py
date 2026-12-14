"""Keep only structured framework state events for the installed test tracker."""
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

TARGET = "app.passengercount/.TrackService"
KINDS = {
    "am_foreground_service_start": "ENTER",
    "am_foreground_service_stop": "EXIT",
    "am_foreground_service_denied": "DENIED",
    "am_foreground_service_timed_out": "TIMED_OUT",
}
LINE = re.compile(r"^\s*(\d+\.\d{3,9})\s+(\d+)\s+\d+\s+[VDIWEF]\s+"
                  r"(am_foreground_service_(?:start|stop|denied|timed_out))\s*:\s*\[([^\[\]]+)\]\s*$")


def summarize(raw, exit_code):
    events = []
    for line in raw.splitlines():
        match = LINE.fullmatch(line)
        if not match:
            continue
        timestamp, emitter_pid, tag, fields = match.groups()
        fields = fields.split(",")
        if len(fields) != 12 or fields[1] != TARGET:
            continue
        user, service, wiu, allow, target_sdk, caller_sdk, deferred, shown, duration, count, reason, fgs_type = fields
        if not all(v.isascii() and v.isdigit() for v in (user, target_sdk, caller_sdk, duration, count, fgs_type)):
            continue
        if user != "0" or reason not in ("UNKNOWN", "STOP_FOREGROUND", "STOP_SERVICE"):
            continue
        if any(bit not in ("0", "1") for bit in (wiu, deferred, shown)) or not re.fullmatch(r"[A-Z0-9_]+", allow):
            continue
        events.append({"timestampNs": int(Decimal(timestamp) * 1_000_000_000),
                       "emitterPid": int(emitter_pid), "state": KINDS[tag],
                       "stopReason": reason, "startReason": allow, "fgsType": int(fgs_type)})
    return {"exit": exit_code, "target": TARGET, "events": events,
            "inferenceLimit": "Events identify framework state and reason, not the original caller. "
                              "Missing events or a failed capture do not exclude a lifecycle path."}


if __name__ == "__main__":
    raw, status = sys.argv[1:]
    print(json.dumps(summarize(Path(raw).read_text(errors="replace"), int(status)), indent=2))
