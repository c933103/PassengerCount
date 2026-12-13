# PR #19: the no-helper failure loses foreground state before replacement

Read-only comparison of the checksummed public diagnostic archives of [October run 120](https://github.com/c933103/PassengerCount/actions/runs/40280094337) and [December trace run](https://github.com/c933103/PassengerCount/actions/runs/49100478939). The full acceptance gate remains failed. These are not app fixes or release evidence.

| Diagnostic arm | From 10,000 ms schedule log to replacement-process log | Target START_FOREGROUND AppOps warning before replacement | Observed |
|---|---:|---|---|
| October no helper | 1,036 ms | No in the matched log interval | Same retained foreground service on PID 3871 |
| October triggered | 2,265 ms | Yes | Denied on PID 3860 |
| December triggered | 1,020 ms | Yes | Denied on PID 3990 |
| December no helper | 1,767 ms | Yes | Denied on PID 3975 |

All four schedules were subsequently shortened by at least one recorded Android memory-pressure event. The October no-helper success and December triggered denial start within 16 ms of each other relative to their own nominal schedule log; elapsed restart delay alone does not sort these four outcomes. That observation does not match CPU load, callback order, UID state transitions, or the collector, and does not establish a causal role for the warning or a universal timing threshold.

The useful December no-helper finding is the complete intermediate **active** record (not a duplicated Restarting entry). It remains service token `9948112`, notification/foreground ID 19, start requested:
- Original PID 2852: foreground true, location type 8, start and while-in-use reasons `PROC_STATE_TOP`.
- During disappearance: actual record `app=null`, old start ID 1, foreground false/type 0 and six DENIED start/while-in-use reasons. The paired partial log has the AppOps warning and does not yet have PID 3975's start line.
- Once PID 3975 attaches: same token and still foreground false/type 0 with all six DENIED, start ID now 2. The independent result remains denied.
- October's no-helper observed-success control retained its same token and the original top-derived start and while-in-use record fields after replacement; it is not proof the app was visibly top then or that GPS/session continuity passed.

For this failure, the loss is already present before the replacement app can call startForeground. That narrows the discriminating question to the system-side write that clears the retained service flags. The summary does not identify the caller, establish AppOps warning causality, or prove there was no unobserved lifecycle action. Neither a longer application wait, the previous no-trigger pass, nor manual resume discharges the automatic recovery requirement. Keep existing security policy and tests intact.

Replay: download original GitHub Actions diagnostic artifacts 12632350216 and 16670810935, then `python3 compare.py october.zip december.zip > replay.json` and compare to `summary.json`. The observer verifies both original ZIP SHA-256 digests and controlling raw log/service sample hashes. It extracts only scoped fields, no raw logs, tokens outside the test service, or device uploads. A terminal dump without an active target is represented as absent **from that dump only**. This is an evidence-only branch.
