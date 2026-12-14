"""Replay bounded method witnesses and four stock API 35 event sequences."""
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

INPUTS = {
    "16720772752": "6b9330be4d196b1a714f584c3943d9fcf4d6cc28e023dfae62fc48a6c0ac00e8",
    "16720933245": "f70c5d76301f7f01acc6f5ac11098c58f4a035c022e5e839afa54ba7a9f5bc09",
}
DEX = "86bd59ffb6ea8575232e154da0a236e182624d82ba564dea27cc0cdd8d1eae78"
PREFIX = b"com.android.server.am.ActiveServices."

def require(ok, label):
    if not ok:
        raise ValueError(label)

def blocks(dump):
    pattern = rb"(?m)^.*?\|\[[a-f0-9]+\] (" + re.escape(PREFIX) + rb"[^\n]+)\n((?:[a-f0-9]{6,8}:.*\n)+)"
    # Restrict scanning to the class segment, avoiding hundreds of MB of unrelated methods.
    first = dump.index(PREFIX + b"<")
    last = dump.index(b"Class descriptor", dump.rindex(PREFIX + b"updateScreenStateLocked:"))
    return {k.decode().split("ActiveServices.", 1)[1]: v.decode()
            for k, v in re.findall(pattern, dump[first-100:last])}

def direct_callers(dump, method):
    op = rb"(?m)^[a-f0-9]{6,8}:[^\n]{0,240}\binvoke-[^\n]{0,400}" + re.escape(b"ActiveServices;." + method + b":")
    out = []
    for hit in re.finditer(op, dump):
        marker = dump.rfind(b"|[", 0, hit.start())
        name = dump[marker:dump.index(b"\n", marker)].split(b"] ", 1)[1].split(b":", 1)[0]
        out.append(name.decode().removeprefix("com.android.server.am."))
    return sorted(out)

def check_path(m):
    def matching(key):
        return next(v for k,v in m.items() if k.startswith(key))
    def lines(body, *terms):
        out = []
        for term in terms:
            hits = [x.split("|",1)[1].split(" //")[0].strip() for x in body.splitlines() if term in x]
            require(len(hits) == 1, term)
            out.append(hits[0])
        return out
    return {
        "queued_recheck": lines(matching("updateForegroundApps:"),
            "0050: iget-boolean", "0052: if-nez", "0058: invoke-virtual",
            "005c: if-eqz", "0063: invoke-virtual"),
        "uid_process_missing_yields_false": lines(matching("isForegroundServiceAllowedInBackgroundRestricted:(ILjava"),
            "0004: invoke-virtual", "0008: if-eqz", "000a: invoke-virtual",
            "000e: if-eqz", "0010: invoke-virtual", "0018: const/4 v1, #int 0", "0019: return"),
        "framework_stop_uses_zero_id": lines(matching("stopAllForegroundServicesLocked:"),
            "0056: const/4 v6, #int 0", "005a: invoke-virtual/range {v4, v5, v6, v7, v8, v9, v10}"),
        "foreground_demotion_reason": lines(matching("setServiceForegroundInnerLocked:"),
            "083a: const/4 v3, #int 2", "083b: const/4 v5, #int 1",
            "0841: invoke-virtual/range"),
        "ordinary_teardown_reason": lines(matching("bringDownServiceLocked:"),
            "0269: const/4 v3, #int 2", "026a: const/4 v5, #int 2",
            "0273: invoke-virtual/range"),
    }

def check_events(raw):
    doc = json.loads(raw)
    require(doc["target"] == "app.passengercount/.TrackService" and doc["exit"] == 0, "capture")
    seq = [(e["state"], e["stopReason"]) for e in doc["events"]]
    require(seq == [("ENTER", "UNKNOWN"), ("EXIT", "STOP_FOREGROUND"), ("DENIED", "UNKNOWN")], "event sequence")
    return seq

def main(paths):
    output = {}
    receipts = {}
    controls = 0
    for p in map(Path, paths):
        require(p.stem in INPUTS and p.stem not in receipts, "fixture identity")
        with p.open("rb") as f:
            require(hashlib.file_digest(f, "sha256").hexdigest() == INPUTS[p.stem], "fixture digest")
        with zipfile.ZipFile(p) as z:
            row = {}
            for n in z.namelist():
                if n.startswith("framework-static.") and n.endswith("/classes.dex-dexdump.stdout"):
                    v = z.read(n)
                    if hashlib.sha256(v).hexdigest() == DEX:
                        output = check_path(blocks(v))
                        # Restrict to the exact retained primary DEX, not a complete dynamic caller set.
                        for method, expected in [
                            (b"stopAllForegroundServicesLocked", [
                                "ActiveServices$BackgroundRestrictedListener.updateBackgroundRestrictedForUidPackage",
                                "ActiveServices.updateForegroundApps",
                                "OomAdjuster.lambda$applyOomAdjLSP$1"]),
                            (b"setServiceForegroundInnerLocked", [
                                "ActiveServices.setServiceForegroundLocked",
                                "ActiveServices.stopAllForegroundServicesLocked"]),
                        ]:
                            callers = direct_callers(v, method)
                            require(callers == expected, method)
                            output[method.decode() + "_direct_callers_in_primary_dex"] = callers
                        corrupt = blocks(v)
                        k = next(k for k in corrupt if k.startswith("stopAllForegroundServicesLocked:"))
                        corrupt[k] = corrupt[k].replace("0056: const/4 v6, #int 0", "0056: const/4 v6, #int 1")
                        try:
                            check_path(corrupt)
                        except ValueError:
                            controls += 1
                        else:
                            raise ValueError("wrong ID accepted")
                        # The equivalent archive dump, if present, need not be byte-identical across runs.
            for k, prefix in [("interleaved-helper",""), ("no-interleaved-helper","no-trigger-control/")]:
                raw = z.read(prefix+"am-trace/fgs-event.json")
                row[k] = check_events(raw)
                try:
                    check_events(raw.replace(b"STOP_FOREGROUND", b"STOP_SERVICE"))
                except ValueError:
                    controls += 1
                else:
                    raise ValueError("ordinary teardown accepted as observed event")
            receipts[p.stem] = row
    require(len(receipts)==2 and output and controls >= 5, "incomplete evidence")
    print(json.dumps({"framework":output,"events":receipts,"negativeControlsPassed":controls}, indent=2))

if __name__ == "__main__":
    main(sys.argv[1:])
