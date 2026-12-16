#!/usr/bin/env python3
"""Offline reader of stock API 35 LooperStats snapshots; no adb or state changes."""
import argparse
import csv
import json
import re
from pathlib import Path

HEADER = ("work_source_uid,thread_name,handler_class,message_name,is_interactive,"
          "message_count,recorded_message_count,total_latency_micros,max_latency_micros,"
          "total_cpu_micros,max_cpu_micros,recorded_delay_message_count,total_delay_millis,"
          "max_delay_millis,exception_count")
TARGET = ("ActivityManager", "com.android.server.am.ActiveServices$ServiceMap", "0x2")

def read_dump(text):
    lines = text.splitlines()
    if (len(lines) < 3 or not re.fullmatch(
            r"Start time: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d", lines[0])):
        raise ValueError("missing exact LooperStats start marker")
    m = re.fullmatch(r"On battery time \(ms\): (\d+)", lines[1])
    if not m or lines[2] != HEADER:
        raise ValueError("missing exact stock API 35 dump schema")
    rows = {}
    for row in csv.reader(lines[3:], strict=True):
        if len(row) != 15:
            raise ValueError("unexpected row width or truncated dump")
        if row[3] in {"OVERFLOW", "HASH_COLLISION"}:
            raise ValueError("aggregation overflow or hash collision")
        key = tuple(row[:5])
        if row[4] not in {"true", "false"} or key in rows:
            raise ValueError("ambiguous aggregated identity")
        if any(not re.fullmatch(r"\d+", x) for x in row[5:]):
            raise ValueError("non-numeric field")
        counts = tuple(map(int, row[5:]))
        if counts[0] != counts[1] or counts[6] > counts[1]:
            raise ValueError("sampled or internally inconsistent counts")
        rows[key] = counts
    return (lines[0], int(m.group(1)), rows)


def bracket(before, after):
    start, battery_start, prev = before
    end, battery_end, later = after
    if start != end or battery_end <= battery_start:
        raise ValueError("reset or no observable on-battery interval")
    if prev.keys() - later.keys():
        raise ValueError("entries disappeared")
    for row, counts in prev.items():
        if any(b < a for a, b in zip(counts, later[row])):
            raise ValueError("counter went backward")
    rows = []
    for row, counts in later.items():
        if row[1:4] != TARGET:
            continue
        old = prev.get(row, (0,) * 10)
        if counts[-1] != old[-1]:
            raise ValueError("target dispatch threw an exception")
        if counts[0] != old[0]:
            rows.append({"work_source": row[0], "interactive": row[4],
                         "completed_delta": counts[0] - old[0]})
    return sorted(rows, key=lambda r: (r["work_source"], r["interactive"]))


def summarize(before_control, after_control, before_trial, after_trial):
    control = bracket(before_control, after_control)
    bracket(after_control, before_trial)
    trial = bracket(before_trial, after_trial)
    if not control:
        raise ValueError("same-message positive control not observed")
    return {"classification": "dispatch_observed" if trial else "no_dispatch_count_in_bracket",
            "control_rows": control, "trial_rows": trial,
            "limit": "Aggregated completed dispatches, not target package, caller, precise time or GPS recovery."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("before_control", "after_control", "before_trial", "after_trial"):
        p.add_argument(name, type=Path)
    ns = p.parse_args()
    try:
        out = summarize(*(read_dump(path.read_text()) for path in vars(ns).values()))
    except (ValueError, csv.Error, OSError) as e:
        print(json.dumps({"classification": "unverified", "reason": str(e)}))
        return 2
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
