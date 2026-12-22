"""Read the logcat file retained by PassengerCount's unmodified race harness."""
import argparse
import json
import pathlib
import re

ROW = re.compile(r"ActivityManager: PC19_FIRST_PLAN now=(\d+) base=(\d+) "
                 r"backoff=(true|false) mem=(-?\d+) enabled=(true|false) "
                 r"extra=(\d+) spacing=(\d+) total=(\d+) queue=(\[.*\]|null) next=(\d+)$")
SCHEDULE = re.compile(r"ActivityManager: Scheduling restart of crashed service app\.passengercount/\.TrackService in (\d+)ms\b")

def analyze(lines, pid, kind, process):
    marker = re.compile(rf"PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-{kind} pid={pid}(?:\s|$)")
    death = re.compile(rf"ActivityManager: Process {re.escape(process)} \(pid {pid}\) has died:")
    markers = [i for i, line in enumerate(lines) if marker.search(line)]
    if len(markers) != 1:
        raise ValueError("expected one exact fixture death marker")
    d = next((i for i in range(markers[0] + 1, len(lines)) if death.search(lines[i])), None)
    if d is None:
        raise ValueError("matching process death not observed")
    s = next((i for i in range(d+1,len(lines)) if SCHEDULE.search(lines[i])), None)
    if s is None:
        raise ValueError("first target Scheduling record not observed")
    candidates = [i for i in range(d+1,s) if 'PC19_FIRST_PLAN' in lines[i]]
    if len(candidates) != 1 or not (row := ROW.search(lines[candidates[0]])):
        raise ValueError("first scheduling trace absent, malformed, or ambiguous")
    now, base, backoff, mem, enabled, extra, spacing, total, queue, observed = row.groups()
    now, base, mem, extra, spacing, total, observed = map(int, (now, base, mem, extra, spacing, total, observed))
    queue = json.loads(queue)
    logged = int(SCHEDULE.search(lines[s])[1])
    if observed - now != logged:
        raise ValueError("instrumented result disagrees with stock Scheduling record")
    if backoff == "false":
        if (mem, enabled, extra, spacing, total, queue) != (-1, "false", 0, 0, 0, None):
            raise ValueError("invalid bypass sentinel")
        return {"status":"fixed-delay-backoff-disabled", "plannedDelayMs":logged}
    if mem not in range(4) or (enabled == "false" and extra):
        raise ValueError("invalid memory level or flag/delay pair")
    if total > 64:
        raise ValueError("queue exceeds complete-capture bound")
    if not isinstance(queue, list) or len(queue) != total or any(type(q) != int for q in queue) or queue != sorted(queue):
        raise ValueError("invalid pending queue")
    def plan(delay, pending):
        t = now + base
        if not pending:
            return max(now + delay, t)
        step = delay + spacing
        while True:
            before = t
            for q in reversed(pending):
                if q - step <= t < q + step:
                    t = q + step
                    break
                if t >= q + step:
                    break
            if t == before:
                return t
    if plan(extra, queue) != observed:
        raise ValueError("queue and delay replay disagree with measured first plan")
    return {"status":"replayed", "baseDelayMs":base, "memoryFactor":mem,
            "memoryExtraEnabled":enabled=="true", "selectedExtraMs":extra,
            "minSpacingMs":spacing, "pendingOffsetsMs":[q-now for q in queue],
            "plannedDelayMs":logged, "ifNoPendingMs":plan(extra,[]) - now,
            "ifNoMemoryExtraMs":plan(0,queue) - now,
            "note":"Arithmetic counterfactuals, not outcomes observed under changed device policy."}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('logcat',type=pathlib.Path); p.add_argument('pid',type=int)
    p.add_argument('--kind',choices=['race','split','valid'],default='race')
    p.add_argument('--process',choices=['app.passengercount','app.passengercount:tracking'],
                   default='app.passengercount:tracking')
    args=p.parse_args()
    try:
        with args.logcat.open('rb') as file:
            data=file.read(32*1024*1024+1)
        if len(data)>32*1024*1024:
            raise ValueError("logcat exceeds 32 MiB")
        result=analyze(data.decode().splitlines(),args.pid,args.kind,args.process)
        print(json.dumps({'kind':'scheduler-configuration-diagnostic-not-acceptance',**result}))
    except (ValueError,OSError) as err:
        print(json.dumps({'status':'unverified','reason':str(err)}))
        raise SystemExit(2)
if __name__=='__main__':
    main()
