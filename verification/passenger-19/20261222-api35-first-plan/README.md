# PassengerCount #19 API 35 first restart-plan diagnostic

PassengerCount exact head: `08611419d180dc87f3f7cc5fecc18e5614219459`.
The two exact PR harness files in exact-pr/ are unchanged. The decoder consumes
the first plan from the existing race harness's retained race-observations
logcat.txt, not a later dumpsys inference. Verify the exact run/fixture/PID.

Framework input: public source android-15.0.0_r1, ActiveServices.java,
SHA-256 53c46c8b932221d3d1223c26b9d873b1b718b3d2f80ee2a0114092360a87664d.
Apply patch from framework root with git apply. The patch is not an app patch
or a stock-image change. Never install in a production device or use the
instrumented result to pass the existing lifecycle/GPS gate.

An isolated custom API 35 guest must be built and booted separately with
the patch, record its fingerprint and services.jar digest, then enable
debug.pc19.firstplan before the diagnostic run (e.g. via an authorized userdebug
shell that allows this property; verify it reads true). Use the unmodified
PassengerCount diagnostic harness and original detached death shape. Collect its
existing threadtime logcat; no adb observation/poll inserted into the first-plan
window. Stock guest acceptance must remain separate. Do not assume the earlier
CI production-like image exactly matches this public source without matching
its framework binary/source provenance.

The package, component and initial-queue membership gate bound the in-framework
trace to a first plan for TrackService. In the backoff path it reads memory
level, extra-delay flag and chosen configured value, min spacing, and queue
times just before final selection under the AMS lock. The selected values feed
the same calculations; the stock log provides an independent delay cross-check.
For a bypass plan a sentinel denotes unused inputs; no attempt is made to
invent counterfactual values. Queue recording is capped at 64 entries; overflow
is explicitly unverified. The capture itself adds a bounded array copy and one
logging operation to a custom build; it is not timing equivalence with stock.

Run `bash test.sh` from this bundle (Python 3, Java 21 source launcher, Git, patch).
Parity tests run original and modified Java policy blocks faithfully extracted
from the same source file with lightweight stubs, then the operational decoder
CLI. These are host tests, not an Android/framework build or emulator run.
Two cases both plan 20,000 ms with 1,000 ms base: a 20,000 ms memory setting
with no peers, and a queued peer at +10,000 ms with no memory surcharge.
Decoder exposes their different counterfactuals. Neither shows which caused the
historical 20,000 ms run, nor why foreground startup was denied after restart.

Remaining: compile and boot the patched custom guest, reproduce both shapes with
exact PR and comparable warmups, capture sufficient first-plan rows, and separately
get the unchanged stock Android 15 recovery/GPS-before-reattachment gate green.
No ADB, Android guest or KVM was available here. No remote writes.
