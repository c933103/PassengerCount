# Android 15 Play: independent queue-spacing discriminator
This experimental fixture tests whether an independent ordinary sticky service
can produce the restart-spacing confounder observed in run 52207199832, without
changing foreground eligibility or global settings. It does **not** alter or
replace PassengerCount's original installed automatic-restart gate.

Four fresh stock Android 15 (Play Store, 4 KiB, 4 GiB) devices cross:
* helper's first FGS entry vs already-listed helper re-promotion;
* third UID's ordinary started service alive vs self-UID kill immediately before
  the target death. Both groups launch the third fixture before target setup.

The queue fixture has no permissions, no foreground service, no network, and
no link to the target/helper. Its self-UID process is signalled only by the
disposable runner after the exact fixture's PID, service and distinct UID are
confirmed. No system process signals, whitelist, settings or AppOps changes.
The ordinary target's already existing disposable synthetic probe and fresh
helper are used, not the actual PassengerCount APK or real user data.

The stock observed schedule must match 1000 ms (short) or the exact arithmetic
for a distinct already-pending competing 1000 ms service restart followed by
the target, with 10000 ms minimum inter-service spacing. A merely long delay,
other apparently pending service, unobserved helper entry, or unverified
full-process absence will not qualify a result. Actual terminal outcome
(promoted, denied, other) and observed timing are kept separate from fixture
qualification. Retain all negative/unqualified runs and raw logs.

Host replay tests exercise the arithmetic and negative controls; generated
shell/Python syntax is checked without changing original scripts. This
independent platform experiment has no original-payload, same-session GPS,
physical-device, product-fix or release acceptance claim. If qualified,
repeat the discriminating comparison with the original diagnostic pair
and original acceptance assertions, preserving actual GPS/journal data.
