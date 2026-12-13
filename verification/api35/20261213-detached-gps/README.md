# Detached GPS persistence diagnostic

The existing installed test can observe foreground recovery, then reattach
instrumentation, then wait for GPS. That does not prove the recorder wrote a
fresh location while still detached. A PID, a foreground flag, a wall-clock
location timestamp or a line seen after reattachment cannot substitute.

This isolated evidence branch adds an opt-in synthetic probe. It does not
change framework eligibility, permissions, manifest, source file used for
ordinary builds, regular acceptance, workflow scheduling or release channels.
In the owned API 35 CI environment only, set the following before building an
otherwise separate validation APK with the existing test key, then build the
lifecycle test APK and run the existing installed runner directly with those
same variables. Do not use the original-gate/post-failure wrapper for this
separate diagnostic APK.

```sh
export CI=true PASSENGER_RESTART_RACE=1 PASSENGER_RESTART_RACE_ONLY=1
export PASSENGER_RESTART_NO_TRIGGER=0 PASSENGER_DETACHED_GPS_PROBE=1
bash android/build.sh
bash scripts/build-android-tests.sh
bash scripts/test-android-installed.sh
```

As in ordinary CI, the SDK, temporary run folder, hardware acceleration and
validation keystore must be present. The build generates a source overlay
under android/build only. It emits no coordinates or session token, and logs
at most 12 samples for the fixed synthetic race survey after a successful
null-intent restart, a newer GPS-provider measurement in Android's elapsed
time, and a real journal `sync()` and stream close. It uses the same
TrackService journal path; no helper accesses the app sandbox or restores the
recorder. The host pairs the receipt with the exact replacement PID, checks
that the UI did not start in the sampled interval, requires a negative UI PID
probe and saves the log and generated-source/APK identity alongside the normal
race inputs. It never reattaches after the observational window and writes
under the separate detached-gps-evidence directory. Existing Android FGS
denials still return failure; missing GPS evidence is unverified, not pass.
This is an instrumented observation, not a release-APK result and not proof of
power-loss durability or of the internal Android policy caller.

```sh
python3 verification/api35/20261213-detached-gps/test_probe.py
npm test
```

The verification branch has a single explicit push filter for a hosted run.
It runs only the separate observation on that ref, preserves raw evidence and
does not upload the diagnostic APK to the regular validation artifact. Normal
PR and default-branch semantics stay intact. The instrumented APK cannot be
fed into the normal acceptance script by accidentally clearing the probe flag.

The first hosted run reached stock API 35 bootstrap and helper warm-up, then ADB
went offline before the target survey began. Diagnostic-only logcat snapshots
now select all six tags the observers consume; the independent full stream is
retained and the native command status must still be successful. This reduces
capture volume but does not establish that logging caused the outage or that a
new run will recover the app. The regular acceptance still uses unfiltered
snapshots, and neither signals nor test timeouts changed.

### Paired no-trigger contrast
The diagnostic branch runs a second freshly booted emulator with the same built APKs,
image setup and warmup, replacing only the other UID's post-death foreground start
with host idle. It uses the triggered run’s recorded command duration and first
service snapshot target, and the existing classifier checks full target absence,
matching source/APK/fingerprint receipts, and timing receipt hashes. It retains
independent exits and raw inputs in `no-trigger-control/`. This leg never reattaches
to the target. Its GPS receipt additionally requires no trigger in the logs and a
fresh synthetic fix written and synced by the replacement PID. The paired step
does not turn the original failure into a pass or establish device-time equivalence.

### Optional late-helper observation after the control succeeds
The evidence branch freezes the original idle result, including the first durably
synced GPS point. Then it starts the same fixture UID as in the interleaved leg,
but only after the replacement tracker is already running and recording. The
helper logs a device-elapsed timestamp after startForeground returns. Verification
requires a later fresh sample synced by the same process/generation, without any
UI/app test reattachment, intervening death or newer tracker. Missing clock, PID
or journal evidence is unverified. Raw log, hashes and the separate native exit
are saved under the idle trial. Nothing about this optional extension can turn
the original interleaved denial into acceptance. Elapsed timestamps establish
qualifying sample order only, not the internal Android policy caller.
