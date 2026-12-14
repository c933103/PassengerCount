# Android 15 tracking-service demotion between process lifetimes

Evidence only for PR #19; no application, CI, device image, permission, timeout, or test-verdict changes.

[The run-bound event observer](../20261213-detached-gps/) captured the target service's Android EventLog transitions. The receipt here independently joins both run ZIPs' successful event capture with each arm's exact classifier-selected ordinary log, by system-server PID and same-emulator logd wall clock. Ordinary log times have millisecond precision. The receipt records the original archive digests, member digests and the matched source lines. The preceding host check independently verified target main + tracking PID absence in each arm; it does not continuously watch the kernel's processes.

| Hosted run | Mode | Tracking death to STOP_FOREGROUND | STOP_FOREGROUND to recorded replacement start |
|---|---|---:|---:|
| 49220558844 | triggered | 507 ms | 724 ms |
| 49220558844 | no trigger after warm-up | 2,113 ms | 116 ms |
| 49220639094 | triggered | 410 ms | 608 ms |
| 49220639094 | no trigger after warm-up | 270 ms | 1,122 ms |

In every arm Android had already reported the main app and original tracking process dead. It reported no intervening PassengerCount main/track start before starting the recorded replacement. After the event, the replacement was denied. This places the event before the replacement's logged launch, not in TrackService's failed startup handler. A log entry isn't exact zygote fork time, and EventLog does not name the underlying caller. The no-trigger arms omit the interleaved trigger; both still used the earlier helper warm-up, whose service stops itself before the target starts. Do not describe this as a helper-free installation.

The exact services.jar already preserved with the observer has two relevant visible paths in ActiveServices: the binder entry uses setServiceForegroundLocked → setServiceForegroundInnerLocked, and the framework package demotion uses stopAllForegroundServicesLocked → setServiceForegroundInnerLocked with a zero ID. The exact updateForegroundApps call site (method offset 0x0063) can reach the second path. The exact isForegroundServiceAllowedInBackgroundRestricted(uid,pkg) predicate returns false when no UID record or no process in the package record exists, even without a demonstrated background-restriction setting. The stop-all path considers ServiceRecords that are still foreground. This makes an internal rescan of a retained record a concrete hypothesis. It does not establish that a rescan ran during the gap, the observed record's process-list membership at that instant, or whether a queued call or another framework route was responsible. The old-process death and later replacement denial are not proof of either route.

Next use an observation that distinguishes the framework caller and its UID/process-record predicate from a queued binder entry, while keeping the existing test and foreground-start rules unchanged. Earlier no-trigger runs in #19 also sometimes observed a foreground replacement; a deterministic claim needs both passing and failing cases and the same capture. A foreground observation still does not prove GPS continuity.
