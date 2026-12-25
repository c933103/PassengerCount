"""Diagnostic-only copies accepting both real Android service-start log spellings.
Original source files and all target/component/death/foreground assertions remain intact."""
from pathlib import Path
import hashlib,sys
root=Path(sys.argv[1]);p=root/'scripts';original='test-android-installed.image-contrast.generated.sh'
def gitblob(f):
 b=f.read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
assert gitblob(p/'test-android-installed.sh')=='df900a591122c31c94c73a5345a44db39327c44c'
assert gitblob(p/'android-restart-race.sh')=='f30b0be0c39cbb0e7417af57364b7236d0d97dfb'
assert gitblob(p/'analyze-android-restart-race.mjs')=='df14f84861503fd2673c5bf750fca6c72578e168'
def substitute(s,old,new,count=1):
 assert s.count(old)==count,(old,s.count(old))
 t=s.replace(old,new)
 assert t.count(new)==count and t.replace(new,old)==s
 return t
analyzer=(p/'analyze-android-restart-race.mjs').read_text()
# Noncapturing alternative keeps the PID extraction and exact component guard.
fixed=substitute(analyzer,'for service ', 'for (?:service|started-service) ')
analyzer_dest='analyze-android-restart-race.api37-log-contrast.generated.mjs'
(p/analyzer_dest).write_text(fixed)
race=(p/'android-restart-race.sh').read_text()
race_dest='android-restart-race.api37-log-contrast.generated.sh'
(p/race_dest).write_text(substitute(race,'scripts/analyze-android-restart-race.mjs','scripts/'+analyzer_dest))
s=(p/original).read_text()
old='grep -E "Start proc [0-9]+:$process/.*for service.*TrackService"'
new='grep -E "Start proc [0-9]+:${process//./[.]}/.*for (service|started-service) [{]app[.]passengercount/app[.]passengercount[.]TrackService[}]"'
s=substitute(s,old,new)
s=substitute(s,'source "$ROOT/scripts/android-restart-race.sh"','source "$ROOT/scripts/'+race_dest+'"',2)
(p/original).write_text(s)
print('DIAGNOSTIC_LOG_GRAMMAR_ONLY: preserve strict target/component and foreground evidence for both Android spellings')
