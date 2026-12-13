#!/usr/bin/env python3
"""Owned-emulator diagnostic: verify the visible recovery entry and a fresh journal append."""
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = "app.passengercount"
ROUTE = "ZZ-RECOVERY"
DESTINATION = "Fixture destination"
WARNING = "Android denied a tracking restart"
POINT = re.compile(
    r"^\d\d-\d\d +\d\d:\d\d:\d\d\.\d+ +(\d+) +\d+ +I PassengerGpsProbe: "
    r"SYNCED synthetic-resume visible_ns=(\d+) gps_ns=(\d+)\s*$"
)

def denied_before_view(receipt, log):
    p = receipt.get("newPid")
    e = receipt.get("evidence", {}).get("log", {})
    if (receipt.get("outcome") != "automatic-restart-denied"
            or receipt.get("process") != PACKAGE + ":tracking"
            or receipt.get("foreground") is not False or receipt.get("interleaved") is not False
            or receipt.get("comparisonEligible") is not True
            or receipt.get("fullAbsenceReceiptVerified") is not True
            or receipt.get("unexpectedTrigger") != -1
            or not isinstance(p, str) or not p.isdecimal() or int(p) <= 0
            or receipt.get("oldPid") == p or len(log) > 16_777_216
            or e.get("bytes") != len(log) or e.get("sha256") != hashlib.sha256(log).hexdigest()):
        return False
    return bool(re.search(
        rf"^\d\d-\d\d +\d\d:\d\d:\d\d\.\d+ +{p} +\d+ +E PassengerTrack: "
        r"Background tracking restart denied; interruption saved; reopen the active survey$",
        log.decode(errors="replace"), re.M))


def ui_nodes(data):
    if not data or len(data) > 2_000_000:
        raise ValueError("Unusable UI hierarchy")
    root = ET.fromstring(data)
    return [n.attrib for n in root.iter("node") if n.get("package") == PACKAGE]

def labels(nodes):
    return [n.get(k, "") for n in nodes for k in ("text", "content-desc")]

def resume_button(data):
    nodes = ui_nodes(data)
    texts = labels(nodes)
    if not any(ROUTE in s and DESTINATION in s for s in texts) or not any(WARNING in s for s in texts):
        raise ValueError("Saved fixture and durable interruption warning are not both visible")
    buttons = [n for n in nodes if n.get("text") == "Resume"
               and n.get("class") == "android.widget.Button"
               and n.get("clickable") == "true" and n.get("enabled") == "true"]
    if len(buttons) != 1:
        raise ValueError("Expected one unambiguous Resume button")
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", buttons[0].get("bounds", ""))
    if not m:
        raise ValueError("Missing screen bounds")
    a, b, c, d = map(int, m.groups())
    if not (0 <= a < c <= 4096 and 0 <= b < d <= 4096):
        raise ValueError("Invalid screen bounds")
    return (a+c)//2, (b+d)//2

def active_survey(data):
    return any(ROUTE + " → " + DESTINATION == x for x in labels(ui_nodes(data)))

def fresh_sample(before, after, pid):
    if not pid.isdecimal() or int(pid) <= 0 or len(before) > 16_777_216 or len(after) > 16_777_216:
        return None
    # A log rotation is not proof of ordering. Pre-click logs must still be the
    # exact prefix; no applying an accidentally stale sample from the old process.
    if not before.endswith(b"\n") or not after.startswith(before):
        return None
    if any((m := POINT.fullmatch(l)) and m[1] == pid for l in before.decode(errors="replace").splitlines()):
        return None
    for line in after[len(before):].decode(errors="replace").splitlines():
        m = POINT.fullmatch(line)
        if m and m[1] == pid and 0 < int(m[2]) < int(m[3]):
            return {"outcome": "explicit-resume-new-synced-fix",
                    "fixture": "pcit-crash-race", "pid": pid,
                    "visibleStartNs": int(m[2]), "locationNs": int(m[3]),
                    "beforeSha256": hashlib.sha256(before).hexdigest(),
                    "afterSha256": hashlib.sha256(after).hexdigest()}
    return None

if __name__ == "__main__":
    try:
        mode, *args = sys.argv[1:]
        if mode == "denial" and len(args) == 2 and denied_before_view(
                json.loads(Path(args[0]).read_bytes()), Path(args[1]).read_bytes()):
            pass
        elif mode == "point" and len(args) == 1:
            print(*resume_button(Path(args[0]).read_bytes()))
        elif mode == "active" and len(args) == 1 and active_survey(Path(args[0]).read_bytes()):
            pass
        elif mode == "sample" and len(args) == 3:
            r = fresh_sample(Path(args[0]).read_bytes(), Path(args[1]).read_bytes(), args[2])
            if not r:
                sys.exit(2)
            print(json.dumps(r))
        else:
            sys.exit(2)
    except (ValueError, OSError, ET.ParseError) as e:
        print(f"EXPLICIT_RESUME_UNVERIFIED: {e}", file=sys.stderr)
        sys.exit(2)
