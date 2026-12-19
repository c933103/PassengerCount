# API 35 independent helper warm-up log capture

The earlier required [Android 15 run](https://github.com/c933103/PassengerCount/actions/runs/40284527890/job/121444980038) reported `automatic-restart-denied`. This change is limited to the separate independent-trigger diagnostic, before the measured interval.

In the [archived diagnostic bundle](https://github.com/c933103/PassengerCount/actions/artifacts/12632864745) (SHA-256 `c9a549e9797d84c909abcedd2e0a6c8f1e65dc70e7a925edecf67dc862cbebeb`, workflow merge `b27e8261bfaca9b70fb426657e04986c3798bea4`), the unfiltered warm-up snapshot ended mid-line at 696,320 bytes with status 255. Its last timestamp was 07:21:50.331. The separate final log records the helper process starting at 07:22:14.389 and the helper's positive warm marker at 07:22:15.062. The reason for the failed ADB operation is not established. The matched leg did not produce a comparable result.

The new collector reads the helper's tag from the main log buffer, bounds each read and records stdout, stderr and status per attempt. It accepts a complete marker only on a clean capture; otherwise it retries within the existing warm-up budget and fails closed if that budget expires. It does not change the original lifecycle assertions, timing slot, trigger, no-trigger control or application behavior. The unfiltered final log remains available for diagnosis.

Local Linux replay from the repository root:

```sh
bash -n scripts/android-restart-race.sh
bash verification/api35-warm-log-20261219/replay.sh
node --test tests/android-restart-race.test.js
```

The focused suite passed 184 tests. The shell replay separately covered ten cases, including an apparently valid marker returned with a failing status, timed-out and empty snapshots, stderr, duplicate and malformed markers, and exhausted retries. These are host-side tests; a new Android 15 run is needed to verify recovery with a fresh location saved to the same survey, without reopening the app.
