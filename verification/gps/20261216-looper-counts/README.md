# Offline verification for Android 15 GPS restart diagnostics

This is an **evidence-only** reader for stock API 35 R09 `dumpsys looper_stats`, not an app change or an acceptance test for GPS recovery.

The exact tagged [service schema](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-15.0.0_r9/services/core/java/com/android/server/LooperStatsService.java#L106-L156) exports completed/sampled/exception counts per work attribution, handler, thread, message and interactive state, skipping its debug metadata. The [counter implementation](https://github.com/aosp-mirror/platform_frameworks_base/blob/android-15.0.0_r9/core/java/com/android/internal/os/LooperStats.java#L95-L179) guards normal collection against charging and represents overflow/collision separately. Reviewed Git blobs `de40b5207a6eaea06fc802d72342a446849811f0` and `bbcea8af2b8747f4f564d5827c7c755feecf7535`. The installed foreground-entry control is documented in [the previous exact-binary reader](https://github.com/c933103/PassengerCount/blob/54dd36ee5f204ed5c3e0cdf2ffd580b4a3e9ca83/verification/gps/20261214/read-looper-path.py).

Only in an already-approved disposable stock emulator using synthetic data, independently record the installed image, build/application revision, collection enablement and sampling interval 1, steady on-battery runtime, untampered full capture exit status, same system server, no reset, and ordered timestamps. Use an ordinary first visible foreground start as the positive control. Then capture both sides of the experimental bracket. Keep a trigger and no-trigger arm separate. Do not change app grants, foreground-service policy, clocks or acceptance times. A dump omits the interval and uses only second precision in the epoch; the parser cannot attest the independent prerequisites. Never feed real-user captures into the public evidence branch.

```sh
python -m unittest discover -s . -v
python verify-looper-brackets.py control-before.txt control-after.txt trial-before.txt trial-after.txt
```

An observed delta means completed messages of that class in the bracket, not the target package, caller, UID lookup, exact dispatch time or GPS recovery. No observed delta is not proof of non-dispatch. A successful automatic recovery still requires a new point in the same survey before opening the UI after all app processes exit. Fixture tests only, no new phone/emulator measurement.
