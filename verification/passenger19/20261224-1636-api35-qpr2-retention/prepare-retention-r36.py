"""Produce a narrow platform-only retention correction against exact AOSP API 35 r36.
No change to app start eligibility, user settings, or firmware distribution."""
import hashlib,difflib,pathlib,sys
root=pathlib.Path(sys.argv[1]);d=pathlib.Path(sys.argv[2])
p=root/'ActiveServices.java';src=p.read_text()
assert hashlib.sha256(p.read_bytes()).hexdigest()=='57ffe6d837f0fc68b8c42e8067478de46fea0be03cb792af28df860d3eb38d0f'
def replace_once(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new,1)
candidate=replace_once(src,'                    stopAllForegroundServicesLocked(uid, packageName);','                    stopAllForegroundServicesLocked(uid, packageName, !restricted);')
candidate=replace_once(candidate,'                            stopAllForegroundServicesLocked(aa.mUid, aa.mPackageName);','                            stopAllForegroundServicesLocked(aa.mUid, aa.mPackageName, true);')
candidate=replace_once(candidate,'''    void stopAllForegroundServicesLocked(final int uid, final String packageName) {
        final ServiceMap smap = getServiceMapLocked(UserHandle.getUserId(uid));''','''    void stopAllForegroundServicesLocked(final int uid, final String packageName) {
        stopAllForegroundServicesLocked(uid, packageName, false);
    }

    // This is only a retention check: never create a restart, grant a new
    // foreground start, or override an explicit restriction or force-stop.
    private boolean shouldRetainUnrestrictedRestartLocked(ServiceMap smap, ServiceRecord r,
            int uid, String packageName) {
        if (r.appInfo.uid != uid || !packageName.equals(r.packageName)
                || r.app != null || !r.isForeground || !r.startRequested
                || !mRestartingServices.contains(r) || r.appInfo.isStopped()
                || r.getFgsAllowStart() == REASON_DENIED) {
            return false;
        }
        final UidRecord uidRec = mAm.mProcessList.getUidRecordLOSP(uid);
        if (uidRec != null && uidRec.getProcessInPackage(packageName) != null) {
            return false;
        }
        final ActiveForegroundApp active = smap.mActiveForegroundApps.get(packageName);
        if (active == null || active.mUid != uid || active.mNumActive <= 0
                || active.mEndTime != 0) {
            return false;
        }
        // ProcessList initializes this same per-package state on real process
        // creation. Unknown and restricted are deliberately not retained.
        return mAppStateTracker != null
                && !mAppStateTracker.isAppBackgroundRestricted(uid, packageName);
    }

    private void stopAllForegroundServicesLocked(final int uid, final String packageName,
            boolean retainUnrestrictedRestart) {
        final ServiceMap smap = getServiceMapLocked(UserHandle.getUserId(uid));''')
candidate=replace_once(candidate,'''                        && !isDeviceProvisioningPackage(r.packageName)) {
                    toStop.add(r);
                }
            }
        }

        // Now stop them all''','''                        && !isDeviceProvisioningPackage(r.packageName)
                        && !(retainUnrestrictedRestart
                            && shouldRetainUnrestrictedRestartLocked(smap, r, uid, packageName))) {
                    toStop.add(r);
                }
            }
        }

        // Now stop them all''')
path='services/core/java/com/android/server/am/ActiveServices.java'
patch=''.join(difflib.unified_diff(src.splitlines(True),candidate.splitlines(True),fromfile='a/'+path,tofile='b/'+path))
(d/'platform-retention-r36.patch').write_text(patch)
(d/'candidate.java').write_text(candidate)
print(patch)
