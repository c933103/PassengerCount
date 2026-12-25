public class TrackerControl {
 static class ProcessRecord { boolean allow; ProcessRecord(boolean a){allow=a;} }
 static class UidRecord { ProcessRecord p; UidRecord(ProcessRecord p){this.p=p;} ProcessRecord getProcessInPackage(String pkg){return p;} }
 static class AppStateTracker { boolean restricted; AppStateTracker(boolean r){restricted=r;} boolean isAppBackgroundRestricted(int uid,String pkg){return restricted;} }
 static class ProcessList { UidRecord u; UidRecord getUidRecordLOSP(int uid){return u;} }
 static class Am { ProcessList mProcessList=new ProcessList(); }
 Am mAm=new Am(); AppStateTracker tracker;
 AppStateTracker getAppStateTracker(){return tracker;}
 boolean isForegroundServiceAllowedInBackgroundRestricted(ProcessRecord app){return app.allow;}
private boolean old(int uid, String packageName) {
        final UidRecord uidRec = mAm.mProcessList.getUidRecordLOSP(uid);
        ProcessRecord app = null;
        return uidRec != null && ((app = uidRec.getProcessInPackage(packageName)) != null)
                && isForegroundServiceAllowedInBackgroundRestricted(app);
    }
private boolean newValue(int uid, String packageName) {
        final UidRecord uidRec = mAm.mProcessList.getUidRecordLOSP(uid);
        final ProcessRecord app = uidRec == null ? null
                : uidRec.getProcessInPackage(packageName);
        if (app != null) {
            return isForegroundServiceAllowedInBackgroundRestricted(app);
        }
        // A sticky service can retain foreground state while its process is
        // being restarted. Process absence is not evidence of app restriction.
        // Use the same package-level restriction source that initializes the
        // replacement process. If the tracker is unavailable, retain the old
        // conservative rejection rather than grant eligibility.
        final AppStateTracker tracker = getAppStateTracker();
        return tracker != null && !tracker.isAppBackgroundRestricted(uid, packageName);
    }
 public static void main(String[] args){
 TrackerControl h=new TrackerControl(); int tests=0, changed=0;
 for(int presence=0;presence<3;presence++)for(int check=0;check<3;check++)for(boolean allow:new boolean[]{false,true}){
 h.mAm.mProcessList.u=presence==0?null:new UidRecord(presence==1?null:new ProcessRecord(allow));
 h.tracker=check==0?null:new AppStateTracker(check==1);
 boolean old=h.old(1,"probe"),updated=h.newValue(1,"probe");
 if(old!=(presence==2&&allow)||updated!=(presence==2?allow:check==2))throw new AssertionError();
 if(old!=updated){if(presence==2||check!=2||old||!updated)throw new AssertionError();changed++;}
 tests++;
 } System.out.printf("18 controls: %d cases changed only for absent package + known unrestricted, live and genuine restriction/unknown unchanged%n",changed);
 }
}
