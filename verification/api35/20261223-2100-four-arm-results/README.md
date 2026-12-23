# Android 15 exact-head four-arm diagnostic readback

Run 51432409951, exact head 6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 (diagnostic-only; unchanged production APK sources). All four device runs received the identical app APK SHA-256 61870b7166c0235c48a3926ef71762d05e574d619ba58d717a43028ce829f624. Build succeeded (host/native/browser, app APK, test APK, exact-parent and file-set checks). Four device gates failed, but not for the same reason.

| Image | Memory (MiB) | Observed pass records / assertion counts | First terminal failure |
|---|---:|---:|---|
| Google APIs 16 KiB | 2560 | 1 / 7 | basics: fixture renderer killed, didCrash=false, priority 2 |
| Google Play 4 KiB | 2560 | 17 / 256 | IPC death relay after real UI starts owner; command exit 255, final log ends mid-run |
| Google APIs 16 KiB | 4096 | 24 / 335 | full-process race automatic FGS restart denied |
| Google Play 4 KiB | 4096 | 24 / 335 | full-process race automatic FGS restart denied |

Counts are explicit PHASE_PASS log records, not whole-gate pass. Four ZIPs downloaded and SHA-256 matched published metadata. Seven classifier results' referenced log/services content matched recorded SHA-256 (7/7 pairs).

**16 KiB / 2560:** At 20:41:00.118 LMKD kills a sandbox renderer pid 3216; 20:41:00.241 kills app pid 3141; 20:41:01.216 kills sandbox renderer pid 3915 (117248 kB RSS, adj 100); at 20:41:01.477 fixture callback records didCrash=false priority 2; at 20:41:01.616 Java assertion fails. Guest log explicitly reports memory watermark breached. Do not label this a native renderer SIGSEGV, or assume every earlier crash has same cause. Test gate now fails closed with actionable attribution.

**Play / 2560:** final log confirms UI process 7768 entered IPC death and at 20:43:51.445 passed 'real UI starts owner before held append'. Archive's separate IPC UI logcat stops during boot-era output and contains invalid multibyte data; final log is incomplete past 20:43:51; exit 255 is not sufficient to establish app, guest or transport death. After-test platform transport receipt says device; no permanent host-offline conclusion. Investigate bounded transport/command status and make log capture timestamp-bounded with byte-safe parsing. Do not weaken gate or retry until green.

**4096:** service-only race restored foreground on both images; full-process race produced new tracking PID 8124 / 8634 but denied foreground at 20:44:06.607 / 20:44:57.529. Both full-process terminal classifiers show interleaved=true, cleanupDuringAbsence=false, triggerBeforeCleanup=false, foreground=false. Both first target restart schedules are 1000 ms in preceding log (20:44:05.545 / 20:44:56.461), not just a high-memory-delay 20-second schedule. Denial occurs despite short plan and across image types. Therefore raising memory isolates the renderer/low-memory confound but does not fix the actual Android 15 service restart defect. The remaining test should capture actual restart admission/allowance mutation and trigger ordering with exact original gates and both service-only/full-process controls, not just collect more generic memory comparisons. No merge requested.

Artifact registry (name | ID | bytes | digest):
```
contrast-apk-pair-6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 | 17706070154 | 1483478 | sha256:0951dd1876fee2fe9478c93afbd1253b10271b7d620b794ff8789606ef60c634
PassengerCount-API35-image-memory-google-apis-16k-2560-6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 | 17705315972 | 65375316 | sha256:567d75e4e7e5bbedf3b8125a6964d8faefc3098c53849e78f9567b354c1b3d9b
PassengerCount-API35-image-memory-google-play-2560-6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 | 17705186492 | 74037976 | sha256:c52915dd3deed9a1bf418c15533dbe5472de0ca175ce8c30f6545c2d5bdcc0e5
PassengerCount-API35-image-memory-google-apis-16k-4096-6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 | 17704996742 | 91262365 | sha256:2b615c5703ff1a072e771ca14332972acc6e1e6f64096603f492de41959084e4
PassengerCount-API35-image-memory-google-play-4096-6a0a802d8c52ed0fa2b2ddcbbdc94496201bece7 | 17703599216 | 90454287 | sha256:860e84112b54b54ce35c89232969a11c5cf0b7b2a9a39db45703127fed5e650f
```
The four device ZIP digests were independently verified; APK-pair artifact metadata is listed separately and not downloaded in this pass. [Hosted run](https://github.com/c933103/PassengerCount/actions/runs/51432409951). The archived run is a time-limited source; the independently verified conclusions and selected nonsecret evidence are preserved here. No credentials or raw authenticated log data copied.
