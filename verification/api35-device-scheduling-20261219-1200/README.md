# Android 15 restart scheduling, run 50482411899

PR head 08611419d180dc87f3f7cc5fecc18e5614219459. GitHub's test merge d8a2d4e7a4521527937a21163cccf5869ce28c55 has the same tree 088f728af783f13244f91dfeb45e6f5c78c3eb68. The original lifecycle failed.

- Lifecycle artifact [17307922063](https://github.com/c933103/PassengerCount/actions/runs/50482411899/artifacts/17307922063), SHA256 6abc9ccfa6ac48bd3c8d3ab47fd75b5f9350f8bbb9a302b25166ec7bd29fd85c.
- Independent diagnostic [17307659091](https://github.com/c933103/PassengerCount/actions/runs/50482411899/artifacts/17307659091), SHA256 e1397d3b94c71fe047eb5ce8ac6259b3038ffc7bf5cb318f4404f85292d088a5.
- Execute `python replay.py lifecycle.zip diagnostic.zip` to recheck receipt log/dump sizes, SHA-256s, event order, and full comparison. The selected synthetic results and host timing numbers are retained here.
- The earlier host dump now starts 253.756 vs 253.858 ms after host absence confirmation (difference 0.102 ms), but guest restart times are 2290 vs 1039 ms with differing memory-pressure schedules. Dump durations: 116.608 vs 218.325 ms. Alignment of host command start corrects one confound, not the device restart chronology. The service-only control promotes but does not prove full absence recovery; foreground observation alone does not prove a fresh saved GPS point before instrumentation reattaches.

Next acceptance: compare guest boot and initial backoff/rerouting without treating host alignment as device matching; reject unmatched arms for inference, and require a post-restart GPS point written into the same saved survey before reattachment. No app code, acceptance changes, merge, release, or fixed claim.
