import assert from 'node:assert/strict';
import path from 'node:path';import {pathToFileURL} from 'node:url';
const root=process.argv[2]||'.';
const original=await import(pathToFileURL(path.resolve(root,'scripts/analyze-android-restart-race.mjs')));
const corrected=await import(pathToFileURL(path.resolve(root,'scripts/analyze-android-restart-race.api37-log-contrast.generated.mjs')));
// Four exact causal log lines from public artifact 17826961114, and the
// positive target service block's relevant fields. Other dump fields omitted.
// Full original actual-log replay was also tested separately.
const trace=[
'12-25 05:13:07.949  5555  5555 I PassengerJournalTest: SIGKILL_AFTER_DETACH prepare-valid pid=5555',
'12-25 05:13:07.957   650   753 I ActivityManager: Process app.passengercount:tracking (pid 5555) has died: prcp FGS ',
'12-25 05:13:07.961   650   753 W ActivityManager: Scheduling restart of crashed service app.passengercount/.TrackService in 1209ms for start-requested',
'12-25 05:13:09.176   650   683 I ActivityManager: Start proc 5842:app.passengercount:tracking/u0a237 for started-service {app.passengercount/app.passengercount.TrackService}'
].join('\n');
const service=['  * ServiceRecord{eb18f1d u0 app.passengercount/.TrackService c:app.passengercount}',
'    app=ProcessRecord{c9a24e4 5842:app.passengercount:tracking/u0a237}',
'    isForeground=true foregroundId=19 types=0x00000008'].join('\n');
const a=original.analyzeRestartRace(trace,service,'5555','valid','app.passengercount:tracking');
assert.equal(a.outcome,'inconclusive');
const cases=[
['actual API37 spelling',trace,service,true],
['previous API35 spelling',trace.replace('for started-service','for service'),service,true],
['bound-service',trace.replace('for started-service','for bound-service'),service,false],
['wrong component',trace.replace('app.passengercount.TrackService}','app.passengercount.OtherService}'),service,false],
['wrong process',trace.replace('Start proc 5842:app.passengercount:tracking','Start proc 5842:app.passengercount:elsewhere'),service,false],
['old PID',trace.replace('Start proc 5842:','Start proc 5555:'),service,false],
['not foreground',trace,service.replace('isForeground=true','isForeground=false'),false],
['wrong service PID',trace,service.replace('5842:app.passengercount','9999:app.passengercount'),false],
['marker absent',trace.split('\n').slice(1).join('\n'),service,false]
];
for(const [name,l,s,expected] of cases){
 const r=corrected.analyzeRestartRace(l,s,'5555','valid','app.passengercount:tracking');
 assert.equal(r.outcome==='foreground-restored',expected,name);
 if(expected)assert.equal(r.newPid,'5842',name)
 console.log(name,'PASS',r.outcome)
}
