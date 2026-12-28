#!/usr/bin/env python3
"""Classify *observed* queue spacing without relying on intended arm."""
import re, datetime
Q="app.passengercount.queuefixture/.QueueService"
T="app.passengercount.stickyprobe/."
def times(log):
    rows=[]
    for line in log.splitlines():
        m=re.search(r"ActivityManager: Scheduling restart of crashed service (\S+) in (\d+)ms for ",line)
        if not m:continue
        try: when=datetime.datetime.strptime("2000-"+line[:18],"%Y-%m-%d %H:%M:%S.%f")
        except ValueError:continue
        rows.append((when,m.group(1),int(m.group(2))))
    return rows
def classify(log, expected):
    rows=times(log)
    ts=[r for r in rows if r[1].startswith(T)]
    qs=[r for r in rows if r[1]==Q]
    if len(ts)!=1:return {"qualified":False,"reason":"target schedule cardinality","targetSchedules":len(ts)}
    t=ts[0]
    if expected:
        if len(qs)!=1:return {"qualified":False,"reason":"fixture schedule cardinality","fixtureSchedules":len(qs)}
        q=qs[0]
        delta=round((t[0]-q[0]).total_seconds()*1000)
        competing=q[2]+10000-delta
        # Observe the ordinary stock minimum inter-service spacing, not merely a long delay.
        # Other competing entries can also lengthen delay; don't credit an ambiguous run.
        other=[r for r in rows if r not in (q,t) and r[0]<=t[0]<r[0]+datetime.timedelta(milliseconds=r[2])]
        ok=0<delta<q[2] and q[2]==1000 and abs(t[2]-competing)<=2 and t[2]>=9000 and not other
        return {"qualified":ok,"targetDelayMs":t[2],"queueDelayMs":q[2],"scheduleDeltaMs":delta,"expectedSpacingMs":competing,"otherPendingByScheduledTime":[r[1:] for r in other],"reason":None if ok else "unqualified competing queue"}
    other=[r for r in rows if r!=t and r[0]<=t[0]<r[0]+datetime.timedelta(milliseconds=r[2])]
    ok=not qs and t[2]==1000 and not other
    return {"qualified":ok,"targetDelayMs":t[2],"fixtureSchedules":len(qs),"otherPendingByScheduledTime":[r[1:] for r in other],"reason":None if ok else "unqualified short control"}
