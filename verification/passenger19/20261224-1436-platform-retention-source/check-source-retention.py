"""Audit actual API35 source for the per-package retention predicate's source of truth."""
import hashlib,json,sys
from pathlib import Path
ROOT=Path(sys.argv[1]); A=Path(sys.argv[2])
sources={
'ProcessList.java':(ROOT/'ProcessList.java','f4ed9143138c6ef1120e53c4d019043ca0ab5763ba4b4cc2c96f0370893c7faf'),
'ProcessStateRecord.java':(ROOT/'ProcessStateRecord.java','d2cb0efb446f6aa4162a48cbe3fd3e851c90ae3eceea9f682c537798cd6f3e9b'),
'ActiveServices.java':(A,'53c46c8b932221d3d1223c26b9d873b1b718b3d2f80ee2a0114092360a87664d')}
docs={}
for name,(p,digest) in sources.items():
 b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==digest,name
 docs[name]=b.decode()
def clause(name,needle,snippets):
 s=docs[name];start=s.index(needle);brace=s.index('{',start);depth=1;j=brace+1
 while depth:
  depth += (s[j]=='{')-(s[j]=='}');j+=1
 body=s[start:j]
 for check in snippets:assert check in body,(name,needle,check)
 return {'file':name,'line':s[:start].count('\n')+1,'bodySha256':hashlib.sha256(body.encode()).hexdigest(),'observed':snippets}
observed=[]
# Actual new-process initialization and subsequent package restriction callback.
s=docs['ProcessList.java'];start=s.index('AppStateTracker ast = mService.mServices.mAppStateTracker;')
end=s.index('final Process.ProcessStartResult startResult;',start)
init=s[start:end]
assert 'ast.isAppBackgroundRestricted(' in init and 'app.info.uid, app.info.packageName' in init and 'app.mState.setBackgroundRestricted(inBgRestricted);' in init
observed.append({'file':'ProcessList.java','line':s[:start].count('\n')+1,'bodySha256':hashlib.sha256(init.encode()).hexdigest(),'observed':['same per-package AppStateTracker source initializes ProcessRecord restriction']})
observed.append(clause('ProcessList.java','void updateBackgroundRestrictedForUidPackageLocked(',['uidRec.forEachProcess','TextUtils.equals(app.info.packageName, packageName)','app.mState.setBackgroundRestricted(restricted)']))
observed.append(clause('ProcessStateRecord.java','boolean isBackgroundRestricted()',['return mBackgroundRestricted;']))
observed.append(clause('ActiveServices.java','public void updateBackgroundRestrictedForUidPackage(',['uid, packageName, restricted','!isForegroundServiceAllowedInBackgroundRestricted(uid, packageName)','!isTempAllowedByAlarmClock(uid)','stopAllForegroundServicesLocked(uid, packageName)']))
observed.append(clause('ActiveServices.java','void updateForegroundApps(ServiceMap smap)',['if (!aa.mAppOnTop)','isForegroundServiceAllowedInBackgroundRestricted(','aa.mUid, aa.mPackageName','stopAllForegroundServicesLocked(aa.mUid, aa.mPackageName)']))
observed.append(clause('ActiveServices.java','private boolean isForegroundServiceAllowedInBackgroundRestricted(int uid, String packageName)',['uidRec != null','uidRec.getProcessInPackage(packageName)) != null','isForegroundServiceAllowedInBackgroundRestricted(app)']))
observed.append(clause('ActiveServices.java','void forceStopPackageLocked(String packageName, int userId)',['smap.mActiveForegroundApps.removeAt(i)','mPendingBringups.removeAt(i)','removeServiceRestartBackoffEnabledLocked(packageName)']))
# Explicit app-op and new foreground request checks remain independent of the proposed retention-only correction.
s=docs['ActiveServices.java'];assert 'AppOpsManager.OP_START_FOREGROUND' in s and 'isForegroundServiceAllowedInBackgroundRestricted(r.app)' in s and 'Service.startForeground() not allowed due to bg restriction' in s
# Retention-only tri-state model for absence, not a new-start permission grant. Existing live-process outcome is untouched.
def old(hasproc,allowed):return hasproc and allowed
def trial(hasproc,allowed,known_restricted,already_scheduled,explicit_force_stop):
 if hasproc:return allowed
 return known_restricted is False and already_scheduled and not explicit_force_stop
n=0
for hasproc in (False,True):
 for allowed in (False,True):
  for restricted in (None,False,True):
   for scheduled in (False,True):
    for stopped in (False,True):
     v=trial(hasproc,allowed,restricted,scheduled,stopped)
     if hasproc:assert v==old(hasproc,allowed)
     if not hasproc and (restricted is not False or not scheduled or stopped):assert not v
     if not hasproc and restricted is False and scheduled and not stopped:assert v
     n+=1
out={'scope':'API35 exact-source and 48 abstract retention-only controls; not device or application fix','tag':'android-15.0.0_r1','sources':{k:v[1] for k,v in sources.items()},'observed':observed,'abstract_controls':n,'limitations':['No observed live AppStateTracker state at demotion; model is not framework implementation.','Force-stop source removes active foreground bookkeeping independently; model explicitly excludes stopped cases.','Separate new foreground permission checks not proposed for change. The real candidate needs an exact supervised framework regression and unchanged stock acceptance.']}
print(json.dumps(out,indent=2))
