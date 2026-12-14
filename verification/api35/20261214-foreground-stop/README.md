# API 35: foreground demotion callers

Evidence only for PassengerCount PR #19, from exact stock Android 15 r9
diagnostic artifacts 16720772752
and 16720933245. No product, permission, runtime configuration, or release
change. The immutable input IDs and SHA-256 hashes are in the reader.

The previously identified pending ServiceMap what=2 runs
`updateForegroundApps`. The archived build's bytecode establishes that this
is not just a notification cleanup: for a non-top entry, its eligibility
lookup returns false when the UID record or matching package process record
is absent. That branch calls `stopAllForegroundServicesLocked`, which calls
`setServiceForegroundInnerLocked` with notification ID zero. The demotion
branch uses stop reason 1, distinct from ordinary `bringDownServiceLocked`
reason 2. The four existing EventLog cases all recorded EXIT with
STOP_FOREGROUND, then DENIED, including both without the interleaved
helper. Thus ordinary service teardown is not the recorded exit reason,
and the queued recheck can account for it without a new app-side
stopForeground call; it is not direct proof that it did.

The exact primary DEX also has two other direct calls to stop-all, from
the background restriction listener and OOM adjustment callback, plus
the separate setServiceForegroundLocked wrapper into the same demotion
method. Caller candidates are not runtime observations. No trace proves
the recheck was dispatched while the UID/package process lookup actually
failed; a detached ServiceRecord is not enough, and the log clocks are
not directly aligned. Distinguish a package ProcessRecord lookup miss from
generic background restriction. Next collect handler dispatch, lookup result
and precise demotion call site on one clock, with target-only lifecycle
controls; do not alter grants or timeouts as a fix.

Replay: put the original two ZIPs next to these files and run
`python3 foreground-stop-path.py 16720772752.zip 16720933245.zip > replay.json`;
`cmp replay.json foreground-stop-path.json`. Negative controls reject an
altered helper notification ID and an ordinary teardown substituted in each
archived event stream.
