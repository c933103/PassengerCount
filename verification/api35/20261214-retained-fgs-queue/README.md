# API 35 service map foreground-recheck witness

PassengerCount PR #19, diagnostic-only readback of the existing synthetic
emulator artefacts 16720772752 and 16720933245. No app, Android platform,
permission, workflow or release change. See the preceding process-gap evidence
for wall-clock event and process identity alignment.

The archived dumps before each crash show one live foreground entry with
`mAppOnTop=false`. In one no-interleaved-helper arm two later dumps still show
the same ServiceRecord foreground, start requested and without an attached
process. Both show a pending ServiceMap `what=2` message with the **same**
absolute uptime deadline (63,967 ms: 63,082+885 and 63,665+302).
The exact fixture services.jar maps this case to
`ActiveServices.updateForegroundApps(ServiceMap)`, not background-start
timeout. The target package was still present in the active foreground
registry in both pending-message snapshots. Other captures show the same
ServiceRecord already demoted while still unattached and eligibility reset.

This is a queued candidate for the observed later demotion, not a direct
dispatch or caller trace. Scheduler timestamps are guest uptime; do not
directly subtract the wall-clock EventLog stamp. Other possible callers,
replacement scheduling and separate boot/third-party activity remain relevant.
The "no-interleaved-helper" arms omit the interleaved helper start only; they
still warm the self-stopping test helper earlier. An observed foreground
record without an attached process is not itself a proof of working tracking
or of independent application-wide process absence; see prior process-gap
receipt for the separate verified death/start window.

## Replay

With the two immutable Actions artefacts already verified and named by ID:

    python3 retained-foreground.py 16720772752.zip 16720933245.zip > recreated.json
    cmp recreated.json retained-foreground.json
    unzip -p 16720772752.zip framework-static.lOVLAh/framework-binary-2zw7_vyz/services.jar > services.jar
    python3 dex-servicemap.py services.jar > dispatch.json
    cmp dispatch.json servicemap-dispatch.json

If the archive member is nested, identify the unique services.jar member by
ZIP listing first and verify SHA-256
1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6.
The readers fail on different input digests. Source asks a genuine package
matched question, emits only a bounded service-state subset, and does not
retain raw unrelated dumps. Inline DEX branch decode is intentionally scoped
and fails closed on a different handler shape.

For a true caller/root attribution, bracket the relevant dispatch around
the EXIT with scoped framework traces, or use stock LooperStats counters
if available and reliable on this disposable diagnostic image, preserving
sampling/battery constraints and controls. A delta alone demonstrates a
handler ran, not that it demoted this record or that it was the only caller.
Do not use changes to framework, power policy, grants or timing gates as
product fixes.
