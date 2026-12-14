#!/usr/bin/env python3
"""PassengerCount #19: exact stock API 35 r9 diagnostic-route readback, not a runtime capture.

Replay with the two original, SHA-bound Actions artifacts named below. The
binary binds the per-user ServiceMap to the ActivityManager handler on its
dedicated ServiceThread and reveals nine direct Java Looper trace-tag calls in
services.jar, none attaching to this thread's constructor/run paths. That
explains why merely enabling another ordinary atrace category is not an
established dispatch recorder for this handler. LooperStats exports thread,
class, message and recorded count independently of a Looper trace tag.

In a disposable stock emulator, first qualify nonempty counted control
messages with stock LooperStats sampling set to one. Charging can make the
collector silently empty. Compare identical bounded windows with the trigger
and no-trigger controls, and test that enabling stats does not materially
change the repro. Expect ActivityManager / ActiveServices$ServiceMap / 0x2
from Android 15 r9's default Handler.getMessageName for message what=2.
These counters are process-wide aggregates: a count can show dispatch only;
it does not identify the user, UID lookup, branch, per-event time or caller.
No phone settings, app grants, behavior, CI, or release is changed here.

AOSP reference (exact tag): https://github.com/aosp-mirror/platform_frameworks_base/tree/android-15.0.0_r9
Expected JSON sha256 when replayed in artifact ID order:
9086155d4cdd577a796ba859b41e8c07fc0f3ccea574cfb3f6c8754f34ac3597
"""
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

JAR = "1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6"
ARTIFACTS = {
    "16720772752": "6b9330be4d196b1a714f584c3943d9fcf4d6cc28e023dfae62fc48a6c0ac00e8",
    "16720933245": "f70c5d76301f7f01acc6f5ac11098c58f4a035c022e5e839afa54ba7a9f5bc09",
}
DEX = "51c668be9387f76e46eec3c5fdaaa1b544f9e76ff14ec7b9983f021c0dafcb85"
HEADERS = re.compile(r"\|\[[0-9a-f]+\] (.*)")
REQUIRED = {
    "bind_service_map": (
        "ActiveServices.getServiceMapLocked:",
        ("ActivityManagerService;.mHandler:", "Handler;.getLooper:", "ServiceMap;.<init>:"),
    ),
    "message_2": (
        "ActiveServices$ServiceMap.handleMessage:",
        ("updateForegroundApps:",),
    ),
    "ams_constructor": (
        "ActivityManagerService.<init>:",
        ('"ActivityManager"', "ServiceThread;.<init>:", "HandlerThread;.getLooper:", "MainHandler;.<init>:"),
    ),
    "stats_commands": (
        "LooperStatsService$LooperShellCommand.onCommand:",
        ('"enable"', '"disable"', '"reset"', '"sampling_interval"'),
    ),
    "stats_csv": (
        "LooperStatsService.dump:",
        ('"handler_class"', '"thread_name"', '"message_name"', '"recorded_message_count"'),
    ),
}

def bound(lines, required):
    return all(any(key in line for line in lines) for key in required)

def inspect(path):
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != ARTIFACTS.get(path.stem):
            raise ValueError("unexpected archived diagnostic capture")
    with ZipFile(path) as z:
        dirs = [n.rsplit("/", 1)[0] for n in z.namelist()
                if n.startswith("framework-static.") and n.endswith("/services.jar")]
        if len(dirs) != 1:
            raise ValueError("ambiguous top-level framework capture")
        root, = dirs
        def entry(name):
            return root + "/" + name
        if sha256(z.read(entry("services.jar"))).hexdigest() != JAR:
            raise ValueError("unexpected stock services.jar")
        if sha256(z.read(entry("classes.dex"))).hexdigest() != DEX:
            raise ValueError("unexpected primary dex")
        setters, hits = [], {k: 0 for k in REQUIRED}
        name, lines, service_map = "", [], False
        def consume():
            for key, (pattern, req) in REQUIRED.items():
                if pattern in name and bound(lines, req):
                    hits[key] += 1
        for i in range(1, 4):
            with z.open(entry(f"classes{'' if i == 1 else i}.dex-dexdump.stdout")) as f:
                for raw in f:
                    if b"Class descriptor  :" in raw:
                        service_map = b"'Lcom/android/server/am/ActiveServices$ServiceMap;'" in raw
                    h = HEADERS.search(raw.decode("utf-8", errors="replace"))
                    if h:
                        consume()
                        name, lines = h[1], []
                        if service_map and re.search(r"\.(getMessageName|getTraceName):", name):
                            raise ValueError("ServiceMap overrides default observation label")
                    if b"Looper;.setTraceTag:(J)V" in raw:
                        setters.append([i, name])
                    if any(pattern in name for pattern, _ in REQUIRED.values()):
                        lines.append(raw.decode("utf-8", errors="replace"))
            consume()
            name, lines = "", []
        if set(hits.values()) != {1} or len(setters) != 9:
            raise ValueError(f"unmatched diagnostic binding: {hits}; setters={setters}")
        if any("ActivityManagerService" in m or "ServiceThread.run" in m for _, m in setters):
            raise ValueError("trace-tag setup found on the relevant call path")
        return {"archive": path.name, "services_jar_sha256": JAR, "required_method_bindings": hits,
                "direct_java_trace_tag_callers": setters}

if __name__ == "__main__":
    assert not bound(["Handler;.notLooper:"], ("Handler;.getLooper:",))
    print(json.dumps([inspect(Path(x)) for x in sys.argv[1:]], indent=2))
