# Event-gated restart queue follow-up

Original independent run 52254381333 (55887318):
* short/cold: 1,000ms restart, qualified FGS denial; helper entry +118ms,
  target foreground cleanup +124ms after death.
* short/warm: 1,000ms restart, qualified recovery.
* long/cold intended arm: target was scheduled first (1,000ms); queue
  component was scheduled 236ms later, at 10,764ms. Not qualified.
* long/warm: competitor 1,000ms before target 10,693ms, exact spacing
  (1,000 + 10,000 - 307). Kernel pid absence was observed before Android
  system-server processed tracking death: helper command at 04.370 vs
  AMS death/UID stop at 04.574. At 11.478, an independent system input
  method's actual FGS entry and target foreground stop share a timestamp,
  6,904ms after death. Target replacement denied promotion at 15.526.
  This is strong evidence that extended absence increases opportunity
  for another app's independent entry to trigger cleanup; it is not an
  isolated comparison of the planned helper.

This generator preserves original fixture/source gates and actual outcomes.
The competing arm waits for its third UID's ordinary 1000ms schedule
event; both helper arms wait for actual target process deaths and UID
stop using a bounded host-side live event stream, and refuse to trigger
after an already-observed replacement process. The qualification now also
reports any third-party foreground-entry event during the absence and
does not count a contaminated arm as a clean causal comparison. No system
component is disabled or manipulated. This is a diagnostic, not acceptance
of actual PassengerCount restart.
