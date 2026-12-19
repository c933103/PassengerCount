# Android 15 restart: service-state readback for run 50482411899

Diagnostic artifact [17307659091](https://github.com/c933103/PassengerCount/actions/runs/50482411899/artifacts/17307659091), SHA-256 `e1397d3b94c71fe047eb5ce8ac6259b3038ffc7bf5cb318f4404f85292d088a5`, exact tested merge `d8a2d4e7a4521527937a21163cccf5869ce28c55`. The locally downloaded archive matches the Actions digest. This supplements the [host/guest timing replay](README.md), not the original acceptance verdict.

Read the foreground observation report in each arm and recompute SHA-256 over the eight corresponding raw service dumps. For every listed target block, independently verify `app`, `isForeground`, and `mAllowStart_noBinding` in the report's indicated raw line interval. Only the selected synthetic app state and source digests are retained here; no raw logs, binaries, runner environment or user data are copied.

| Arm / dump | Target listings | App attached | Foreground flag | Recorded no-binding start reason | Dump SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Triggered before | active | yes | true | PROC_STATE_TOP | `80cfb88cac730c2d45641e610f227cf7f52856f2dad92334a25d862cd79148f2` |
| Triggered E3wWon | none | not observed | not observed | not observed | `b394d67947db1ac8623d01619cd842831f9a2b527c4ad6f2c478fcad2a831437` |
| Triggered EM5ww7 | active + pending | no | false | DENIED | `bb4c755c978186dc58ffedb3445bffd4a650823c7ab1d7e250a552994f36acd7` |
| Triggered ZYDX5o | active + restarting | no | false | DENIED | `6ba460b7e2e602e663619e9ca21c283ac09874ba3a24e7a6f3e02c1628af454a` |
| Triggered hK2d6U | active + restarting | no | false | DENIED | `4b7b2367ab31b4c6001c38dd9a7601d37d83e3a721cdefd10ddfd592b9239281` |
| No-trigger before | active | yes | true | PROC_STATE_TOP | `ad209d18091c15930d91686889251057408cc8f0084834c67cf6ac251a27736e` |
| No-trigger NMBkVu | active + restarting | **no** | **true** | PROC_STATE_TOP | `daa093e6279501faeb7b6345b098382995e65a27813741b9aad00ed2059e65d3` |
| No-trigger Z6FPui | active | yes | true | PROC_STATE_TOP | `e1a9901ab95351486346d11ec90f9f027788bd9ce9c03f7c805aab8d59cbc709` |

The positive control exhibits a foreground service flag even while no process is attached to the service record. **The flag alone is not proof of a restored process, location foreground service, or recovered survey.** Count two listings of the same service record once. Random attempt names are identifiers, not chronology; the stored reason is a field snapshot, not a caller-stack trace or evidence that the next foreground request is authorized. Dumps take locks and the arms have unequal guest restart timing, even though the first host samples started only 0.102 ms apart.

The next installed test must join the new PID to the attached foreground service and require the new GPS point in the original survey before instrumentation or UI reattaches, using a matched guest-timing control. No app code, workflow, permission, merge, release or acceptance gate was changed.
