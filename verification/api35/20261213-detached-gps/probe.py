#!/usr/bin/env python3
"""Generate an opt-in diagnostic overlay, or validate a pre-reattachment log."""
import json
import hashlib
import os
import re
import sys
from pathlib import Path

FIXTURE = "pcit-crash-race"
PROCESS = "app.passengercount:tracking"
UI = "app.passengercount"
LOG = re.compile(
    r"^\d\d-\d\d +\d\d:\d\d:\d\d\.\d+ +(\d+) +\d+ +I PassengerGpsProbe: "
    r"SYNCED synthetic-race sticky_ns=(\d+) gps_ns=(\d+)\s*$"
)

def inspect(receipt, lines, control=False):
    if receipt.get("foreground") is not True or receipt.get("process") != PROCESS:
        return None
    if control:
        if (receipt.get("outcome") != "foreground-observed-no-trigger"
                or receipt.get("interleaved") is not False
                or receipt.get("comparisonEligible") is not True
                or receipt.get("fullAbsenceReceiptVerified") is not True
                or receipt.get("unexpectedTrigger") != -1
                or receipt.get("pairProvenance", {}).get("status") != "matching-exact-receipts"
                or receipt.get("comparisonTiming", {}).get("status") != "host-deadline-targeted-not-equivalent"
                or any("PassengerRaceTrigger: RACE_TRIGGER_" in line for line in lines)):
            return None
    elif receipt.get("outcome") != "foreground-restored" or receipt.get("interleaved") is not True:
        return None
    old, new = receipt.get("oldPid"), receipt.get("newPid")
    if not all(isinstance(p, str) and p.isdecimal() and int(p) > 0 for p in (old, new)) or old == new:
        return None
    death = next((i for i, line in enumerate(lines)
                  if f"ActivityManager: Process {PROCESS} (pid {old}) has died:" in line), None)
    if death is None:
        return None
    tail = lines[death + 1:]
    # Do not accept a window where the UI reappeared or the replacement died.
    if any(re.search(rf"ActivityManager: Start proc \d+:{re.escape(UI)}/", line)
           or f"ActivityManager: Process {PROCESS} (pid {new}) has died:" in line
           or re.search(rf"ActivityManager: Start proc (?!{new}:)\d+:{re.escape(PROCESS)}/", line)
           for line in tail):
        return None
    start = next((i for i, line in enumerate(tail) if
                  f"ActivityManager: Start proc {new}:{PROCESS}/" in line and
                  "for service {app.passengercount/app.passengercount.TrackService}" in line), None)
    if start is None:
        return None
    for line in tail[start + 1:]:
        found = LOG.fullmatch(line)
        if found and found[1] == new and 0 < int(found[2]) < int(found[3]):
            return {"outcome": "fresh-synthetic-gps-synced-before-reattach",
                    "newPid": new, "stickyElapsedNs": int(found[2]), "gpsElapsedNs": int(found[3])}
    return None

LATE = re.compile(
    r"^\d\d-\d\d +\d\d:\d\d:\d\d\.\d+ +(\d+) +\d+ +I PassengerRaceTrigger: "
    r"RACE_TRIGGER_FOREGROUND pid=(\d+) uid=(\d+) elapsed_ns=(\d+)\s*$"
)

def inspect_late(before, lines):
    if before.get("outcome") != "fresh-synthetic-gps-synced-before-reattach":
        return None
    pid, sticky, first = [before.get(k) for k in ("newPid", "stickyElapsedNs", "gpsElapsedNs")]
    if (not isinstance(pid, str) or not pid.isdecimal() or int(pid) <= 0
            or type(sticky) is not int or type(first) is not int or not 0 < sticky < first):
        return None
    start = next((i for i, line in enumerate(lines)
                  if (m := LOG.fullmatch(line)) and m.groups() == (pid, str(sticky), str(first))), None)
    helper = [(i, m) for i, line in enumerate(lines) if (m := LATE.fullmatch(line))]
    entering = [i for i, line in enumerate(lines) if "PassengerRaceTrigger: RACE_TRIGGER_ENTER " in line]
    if start is None or len(helper) != 1 or len(entering) != 1:
        return None
    index, marker = helper[0]
    late = int(marker[4])
    if not start < entering[0] < index or marker[1] != marker[2] or marker[1] == pid or late <= first:
        return None
    tail = lines[start + 1:]
    if any(re.search(rf"ActivityManager: Start proc \d+:{re.escape(UI)}(?:/|\s)", line)
           or f"ActivityManager: Process {PROCESS} (pid {pid}) has died:" in line
           or re.search(rf"ActivityManager: Start proc \d+:{re.escape(PROCESS)}/", line)
           or ("app.passengercount/.TrackService" in line and "mAllowStartForeground false" in line)
           for line in tail):
        return None
    for line in lines[index + 1:]:
        m = LOG.fullmatch(line)
        if m and m[1] == pid and int(m[2]) == sticky and int(m[3]) > late:
            return {"outcome": "fresh-synthetic-gps-after-late-helper", "newPid": pid,
                    "stickyElapsedNs": sticky, "firstGpsElapsedNs": first,
                    "helperPid": marker[1], "helperElapsedNs": late, "gpsElapsedNs": int(m[3])}
    return None

def instrument(src, dest):
    java = src.read_text(encoding="utf-8")
    changes = [
        ("    private TrackSession.Request recording;",
         "    private TrackSession.Request recording;\n    private long syntheticStickyNs;\n    private long syntheticVisibleNs;\n    private int syntheticProbeSamples;"),
        ("        beginUpdates();\n        return START_STICKY;",
         f'        syntheticStickyNs = intent == null && "{FIXTURE}".equals(requested.id)\n'
         "            ? SystemClock.elapsedRealtimeNanos() : 0;\n"
         f'        syntheticVisibleNs = intent != null && ACTION_START.equals(intent.getAction()) && "{FIXTURE}".equals(requested.id)\n'
         "            ? SystemClock.elapsedRealtimeNanos() : 0;\n"
         "        syntheticProbeSamples = 0;\n"
         "        beginUpdates();\n        return START_STICKY;"),
        ("                out.getFD().sync();\n            }",
         "                out.getFD().sync();\n            }\n"
         f'            if (syntheticStickyNs > 0 && syntheticProbeSamples < 12 && "{FIXTURE}".equals(target.id)\n'
         "                    && LocationManager.GPS_PROVIDER.equals(location.getProvider())\n"
         "                    && location.getElapsedRealtimeNanos() > syntheticStickyNs) {\n"
         '                android.util.Log.i("PassengerGpsProbe", "SYNCED synthetic-race sticky_ns="\n'
         '                    + syntheticStickyNs + " gps_ns=" + location.getElapsedRealtimeNanos());\n'
         "                syntheticProbeSamples++;\n            }\n"
         f'            if (syntheticVisibleNs > 0 && "{FIXTURE}".equals(target.id)\n'
         "                    && LocationManager.GPS_PROVIDER.equals(location.getProvider())\n"
         "                    && location.getElapsedRealtimeNanos() > syntheticVisibleNs) {\n"
         '                android.util.Log.i("PassengerGpsProbe", "SYNCED synthetic-resume visible_ns="\n'
         '                    + syntheticVisibleNs + " gps_ns=" + location.getElapsedRealtimeNanos());\n'
         "                syntheticVisibleNs = 0;\n            }"),
    ]
    for before, after in changes:
        if java.count(before) != 1:
            raise ValueError("Original source anchor is missing or ambiguous")
        java = java.replace(before, after)
    with dest.open("x", encoding="utf-8") as f:
        f.write(java)

def main(args):
    if len(args) != 3:
        raise ValueError("Expected instrument SOURCE OUTPUT or verify RACE-JSON THREADTIME-LOG")
    mode, first, second = args
    if mode == "instrument":
        if any(os.environ.get(k) != v for k, v in {
            "CI": "true", "PASSENGER_RESTART_RACE": "1",
            "PASSENGER_RESTART_RACE_ONLY": "1", "PASSENGER_DETACHED_GPS_PROBE": "1",
        }.items()) or os.environ.get("PASSENGER_RESTART_NO_TRIGGER", "0") != "0":
            raise ValueError("Probe is restricted to the owned triggered diagnostic")
        instrument(Path(first), Path(second))
        return 0
    if mode in ("verify", "verify-control", "verify-late"):
        with Path(first).open("rb") as f:
            raw = f.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("Oversized classifier input")
        receipt = json.loads(raw)
        with Path(second).open("rb") as f:
            data = f.read(16_777_217)
        if len(data) > 16_777_216 or not isinstance(receipt, dict):
            raise ValueError("Invalid or oversized observation")
        lines = data.decode("utf-8", errors="replace").splitlines()
        if mode == "verify-late":
            result = inspect_late(receipt, lines)
            if result:
                result["beforeSha256"] = hashlib.sha256(raw).hexdigest()
                result["logSha256"] = hashlib.sha256(data).hexdigest()
        else:
            result = inspect(receipt, lines, mode == "verify-control")
        if result:
            print(json.dumps(result))
            return 0
        return 2
    raise ValueError("Unknown operation")

if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError) as error:
        print(f"DETACHED_GPS_UNVERIFIED: {error}", file=sys.stderr)
        sys.exit(2)
