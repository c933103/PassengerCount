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

### Optional visible recovery after a real denial

In the owned no-trigger diagnostic, `PASSENGER_DENIAL_UI_RESUME=1` keeps a
single resumable synthetic survey on Home instead of the otherwise blank
workspace. It does not change when the old process is killed or what counts
as an automatic restart. Only after a classifier-confirmed real policy denial,
the exact retained log on the denied PID, and absence of a live foreground
service, use Home and the actual visible **Resume** button. The fixture
requires the existing interruption warning and same survey in the count view,
and a native GPS measurement after explicit foreground start, logged only
after journal sync. A subsequent isolated journal readback checks the original
entry/boarding count, earlier coordinates, a single interruption and a new
point, all under the same survey ID. No provider upload, direct framework
restart, new permission, held-open activity, or weakened background criterion.

The original automatic denial keeps exit 1 even when the optional recovery
succeeds. Read that second outcome from `ui-resume-after-denial.exit-code.txt`;
an absent file means the scenario did not reach a verified denial boundary. A
GPS receipt alone is not the supplemental journal check. The build and workflow
remain verification-only; no APK is released.

### Target-only framework event capture (Dec 14)

Used the digest-verified original [49100478939 artifact](https://github.com/c933103/PassengerCount/actions/runs/49100478939/artifacts/16670810935) to inspect the exact installed Android 15 `services.jar`, SHA-256 `1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6`. In its `ActiveServices` disassembly:
- `logFGSStateChangeLocked` calls StatsD atom 60 at DEX code offset `00e6`; its emitted arguments omit the stop-reason argument. Instead the event-log write at `0140` includes the converted reason (conversion at `0132`). EXIT uses event tag 30102 (`00f2`).
- Ordinary demotion emits EXIT reason 1 and clears type and allowance state; unless removal/detachment is requested, it can leave the notification ID on the **same** service record. Full teardown emits EXIT reason 2 and explicitly writes foreground ID zero. Both can finish START_FOREGROUND AppOps. The two patterns are static candidates, not an identification of the caller. The existing stock trace's filtered target lines had no explicit demotion marker; existing logcat did not include the events buffer.
- The verification-only collector runs **after** the decisive existing observation, with a bounded read-only dump of the ordinary Android events buffer. It retains only parsed system-event rows naming the exact tracker; no raw events or unrelated app records leave the disposable runner. No main/PR behavior, permissions, process state, gate timings, and classifier exits are changed. Host fixtures cover stop kinds, exact target and Android user, malformed/other rows, and unmatched/failed collection.
- A real earlier ENTER, subsequent matching EXIT and qualifying DENIED on this single disposable emulator could discriminate ordinary demotion from full teardown. Require agreement with the existing lifecycle evidence, do not treat a failed or missing event as a negative, and do not claim the exit record alone proves which caller invoked that path. If no corroborated event is observed, keep the causal result unverified.
