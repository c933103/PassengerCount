#!/usr/bin/env python3
"""Generate a strictly diagnostic, target-scoped patch against android-15.0.0_r1."""
import argparse, hashlib, pathlib, difflib
EXPECTED={'ActiveServices.java':'53c46c8b932221d3d1223c26b9d873b1b718b3d2f80ee2a0114092360a87664d','ServiceRecord.java':'53a72fff3f9273485be0868c2eb2d693cde60ef3f256b96780b1e03e199ed8ae'}
p=argparse.ArgumentParser();p.add_argument('source',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);p.add_argument('--patch',type=pathlib.Path);a=p.parse_args()
def replace_once(s,old,new):
 assert s.count(old)==1,(old[:90],s.count(old));return s.replace(old,new,1)
def append_before_end(s,begin,end,stmt):
 b=s.index(begin);e=s.index(end,b);part=s[b:e];marker='\n    }\n';i=part.rindex(marker);return s[:b]+part[:i]+'\n'+stmt+part[i:]+s[e:]
src={k:(a.source/k).read_text() for k in EXPECTED}
assert all(hashlib.sha256((a.source/k).read_bytes()).hexdigest()==h for k,h in EXPECTED.items())
r=src['ServiceRecord.java']
helper='''    // PCFGS mutation witness: only this synthetic userdebug guest and exact service.
    void tracePassengerFgsMutation(String event, int callingPid, int callingUid) {
        if (!Build.IS_DEBUGGABLE || !"app.passengercount".equals(packageName)
                || !"app.passengercount.TrackService".equals(name.getClassName())
                || !android.os.SystemProperties.getBoolean("debug.pc.fgs_mutation", false)) {
            return;
        }
        final StringBuilder path = new StringBuilder();
        final StackTraceElement[] frames = new Throwable().getStackTrace();
        for (int i = 1; i < Math.min(frames.length, 6); i++) {
            if (path.length() > 0) path.append('>');
            path.append(frames[i].getMethodName());
        }
        Slog.i("PCFGS_MUTATION", "event=" + event
                + " elapsedNs=" + SystemClock.elapsedRealtimeNanos()
                + " record=" + System.identityHashCode(this)
                + " uid=" + appInfo.uid + " pid=" + (app == null ? -1 : app.getPid())
                + " pidArg=" + callingPid + " uidArg=" + callingUid
                + " wiu=" + mAllowWiu_noBinding + "," + mAllowWiu_inBindService + "," + mAllowWiu_byBindings
                + " start=" + mAllowStart_noBinding + "," + mAllowStart_inBindService + "," + mAllowStart_byBindings
                + " entering=" + mAllowStartForegroundAtEntering
                + " fg=" + isForeground + " required=" + fgRequired + " count=" + mStartForegroundCount
                + " path=" + path);
    }

'''
r=replace_once(r,'    void clearFgsAllowWiu() {',helper+'    void clearFgsAllowWiu() {\n        tracePassengerFgsMutation("clear-wiu-before", -1, -1);')
r=replace_once(r,'        mAllowWiu_byBindings = REASON_DENIED;\n    }\n\n    void clearFgsAllowStart()', '        mAllowWiu_byBindings = REASON_DENIED;\n        tracePassengerFgsMutation("clear-wiu-after", -1, -1);\n    }\n\n    void clearFgsAllowStart()')
r=replace_once(r,'    void clearFgsAllowStart() {','    void clearFgsAllowStart() {\n        tracePassengerFgsMutation("clear-start-before", -1, -1);')
r=replace_once(r,'        mAllowStart_byBindings = REASON_DENIED;\n    }','        mAllowStart_byBindings = REASON_DENIED;\n        tracePassengerFgsMutation("clear-start-after", -1, -1);\n    }')
r=replace_once(r,'        app = proc;\n        updateProcessStateOnRequest();','        tracePassengerFgsMutation("set-process-before", pid, -1);\n        app = proc;\n        tracePassengerFgsMutation("set-process-after", pid, -1);\n        updateProcessStateOnRequest();')
s=src['ActiveServices.java']
s=replace_once(s,'            boolean forBoundFgs) {\n\n        @ReasonCode int allowWiu;', '            boolean forBoundFgs) {\n        r.tracePassengerFgsMutation("restrict-before:" + inBindService + ":" + forBoundFgs, callingPid, callingUid);\n\n        @ReasonCode int allowWiu;')
s=append_before_end(s,'    private void setFgsRestrictionLocked(String callingPackage,\n            int callingPid, int callingUid, Intent intent, ServiceRecord r, int userId,\n            BackgroundStartPrivileges backgroundStartPrivileges, boolean inBindService,\n            boolean forBoundFgs)', '    void resetFgsRestrictionLocked(ServiceRecord r)', '        r.tracePassengerFgsMutation("restrict-after:" + inBindService + ":" + forBoundFgs, callingPid, callingUid);')
s=replace_once(s,'    void resetFgsRestrictionLocked(ServiceRecord r) {\n        r.clearFgsAllowWiu();','    void resetFgsRestrictionLocked(ServiceRecord r) {\n        r.tracePassengerFgsMutation("reset-before", -1, -1);\n        r.clearFgsAllowWiu();')
s=replace_once(s,'        r.updateAllowUiJobScheduling(r.isFgsAllowedWiu_forStart());\n    }\n\n    boolean canStartForegroundServiceLocked', '        r.updateAllowUiJobScheduling(r.isFgsAllowedWiu_forStart());\n        r.tracePassengerFgsMutation("reset-after", -1, -1);\n    }\n\n    boolean canStartForegroundServiceLocked')
s=replace_once(s,'                    toStop.add(r);\n                }\n            }\n        }\n\n        // Now stop them all', '                    r.tracePassengerFgsMutation("stop-all-selected", -1, uid);\n                    toStop.add(r);\n                }\n            }\n        }\n\n        // Now stop them all')
s=replace_once(s,'            setServiceForegroundInnerLocked(r, 0, null, 0, 0,\n                    0);\n        }\n    }\n\n    /**\n     * Information about an app', '            r.tracePassengerFgsMutation("stop-all-before", -1, uid);\n            setServiceForegroundInnerLocked(r, 0, null, 0, 0,\n                    0);\n            r.tracePassengerFgsMutation("stop-all-after", -1, uid);\n        }\n    }\n\n    /**\n     * Information about an app')
a.output.mkdir(parents=True,exist_ok=True);result={'ActiveServices.java':s,'ServiceRecord.java':r}
patch=[]
for k,v in result.items():
 (a.output/k).write_text(v)
 patch.extend(difflib.unified_diff(src[k].splitlines(True),v.splitlines(True),fromfile='a/services/core/java/com/android/server/am/'+k,tofile='b/services/core/java/com/android/server/am/'+k))
if a.patch:a.patch.write_text(''.join(patch))
print('Generated two exact-source patches; helper only observes scoped state; no accepted outcome claimed.')
