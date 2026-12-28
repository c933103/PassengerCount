# API35 Play FGS restart spacing: observed competing service
Source: run https://github.com/c933103/PassengerCount/actions/runs/52207199832
exact diagnostic 2e126b55adb30bb6ba7b1c9c77666f197a66707f. Original
artifact 18013903621, exact SHA verified by replay script. The replay
only extracts synthetic hosted test events and relevant target-service
snapshot fields. It does not modify Android, the app or acceptance.

New-entry arm:
- 02:12:18.829 Settings Intelligence process killed for package change.
- 02:12:18.854 that unrelated service scheduled restart in 1000 ms.
- 02:12:19.548 original tracking PID died.
- 02:12:19.549 TrackService restart scheduled in 10,305 ms (695 ms
  after the unrelated service schedule), before the helper entered.
- 02:12:19.689 separate test helper started with shell allowance.
- 02:12:19.702 tracking UID AppOps reports START_FOREGROUND not started.
- 02:12:29.955 tracking replacement process start.
- 02:12:30.379 foreground entry denied.

Preseed arm:
- Prior unrelated Settings Intelligence scheduling 02:14:21.824.
- 02:14:41.162 target scheduled restart in 1000 ms; no still-pending
  competing schedule observed in the retained log at target scheduling.
- 02:14:42.213 target replacement started and subsequently passed the
  same-survey durable synthetic GPS witness before reattachment.

Official AOSP Android 15 r1
[ActiveServices.java](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-15.0.0_r1/services/core/java/com/android/server/am/ActiveServices.java#5358)
spaces pending service restarts; [ActivityManagerConstants.java](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-15.0.0_r1/services/core/java/com/android/server/am/ActivityManagerConstants.java#213)
specifies baseline 1,000 ms initial and 10,000 ms inter-service delay.
Observed calculation: 1,000 + 10,000 − 695 = 10,305 ms, exactly matching
the first arm; 1,000 ms matches the no competing-schedule arm. This is
strong evidence of the restart-spacing confounder; not proof of exact
queue membership/constants from the Play binary. No change to the original
automatic restart acceptance or a claim that arbitrary competing services
cause permission cleanup. Cleanup was observed during absence; the AppOps error was within
154 ms of death, not after 10 seconds, so the longer delay is not proven
to be the direct mechanism.

Next: compare helper placement while independently controlling and
recording the service-restart queue and spacing, in a disposable stock
emulator. A separate-UID synthetic sticky-service fixture should
produce ordinary scheduler competition, not change policy settings,
whitelist the target or force an early restart. Preserve exact original
acceptance and distinguish the manufactured competing condition from
normal unassisted restart.
