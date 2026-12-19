"""Compare device-side restart scheduling in CI run 50482411899; no emulator needed."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

CASES = (
    (0, "", "full absence + trigger (main)"),
    (0, "service-only-race/", "service only + trigger"),
    (1, "", "full absence + trigger (independent)"),
    (1, "no-trigger-control/", "full absence + no trigger"),
)

def compare(z, prefix, label):
    receipt = json.loads(z.read(prefix + "race-result.json"))
    trace = {}
    for key in ("log", "services"):
        entry = receipt["evidence"][key]
        member = Path(entry["path"])
        if member.is_absolute() or ".." in member.parts:
            raise ValueError("Unexpected archive path")
        raw = z.read(prefix + str(member))
        if len(raw) != entry["bytes"] or hashlib.sha256(raw).hexdigest() != entry["sha256"]:
            raise ValueError(f"Evidence mismatch: {prefix}{member}")
        trace[key] = raw
    log = trace["log"].decode(errors="replace").split("\n")
    ix = receipt["lines"]

    def ms(i):
        at = dt.datetime.strptime("2026-" + log[i][:18], "%Y-%m-%d %H:%M:%S.%f")
        return (at - dt.datetime(2026, 12, 19)) // dt.timedelta(milliseconds=1)

    target = re.escape(receipt["process"])
    service = re.escape("app.passengercount/.TrackService")
    required = {
        "scheduled": f"Scheduling restart of crashed service {service} in ([0-9]+)ms for start-requested",
        "start": f"Start proc {receipt['newPid']}:{target}/",
        "death": f"Process {target} \\(pid {receipt['oldPid']}\\) has died",
        "denied": f"mAllowStartForeground false: service {service}",
        "promoted": "PassengerRaceTrigger: RACE_TRIGGER_FOREGROUND pid=",
    }
    matches = {}
    for k, pattern in required.items():
        i = ix[k]
        if i < 0 and k in {"denied", "promoted"}:
            continue
        match = re.search(pattern, log[i]) if 0 <= i < len(log) else None
        if match is None:
            raise ValueError(f"{label}: invalid {k} evidence pointer")
        matches[k] = match
    s, start = ix["scheduled"], ix["start"]
    if not ix["death"] <= s < start or ("denied" in matches and ix["denied"] < start):
        raise ValueError("Invalid event order")
    if "promoted" in matches and not s <= ix["promoted"] < start:
        raise ValueError("Invalid trigger order")
    replans = []
    for i in range(s + 1, start):
        m = re.search(f"Rescheduling restart of crashed service {service} in ([0-9]+)ms for mem-pressure-event", log[i])
        if m:
            replans.append({"after_schedule_ms": ms(i) - ms(s), "new_delay_ms": int(m[1])})
    return {
        "case": label,
        "outcome": receipt["outcome"],
        "initial_delay_ms": int(matches["scheduled"][1]),
        "memory_pressure_reschedules": replans,
        "actual_schedule_to_process_start_ms": ms(start) - ms(s),
        "trigger_promotion_after_schedule_ms": ms(ix["promoted"]) - ms(s) if "promoted" in matches else None,
        "process_start_to_denial_ms": ms(ix["denied"]) - ms(start) if "denied" in matches else None,
        "log_sha256": receipt["evidence"]["log"]["sha256"],
        "services_sha256": receipt["evidence"]["services"]["sha256"],
    }

def main():
    with ZipFile(sys.argv[1]) as original, ZipFile(sys.argv[2]) as diagnostic:
        files = (original, diagnostic)
        report = [compare(files[i], prefix, label) for i, prefix, label in CASES]
        print(json.dumps(report, indent=2))

if __name__ == "__main__":
    main()
