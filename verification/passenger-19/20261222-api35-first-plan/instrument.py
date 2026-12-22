"""Generate an isolated API35-r1 diagnostic patch; never modifies its input."""
import difflib
import pathlib
import sys

source = pathlib.Path(sys.argv[1]).read_text()
def once(old, new):
    global source
    if source.count(old) != 1:
        raise SystemExit(f"expected exactly one AOSP anchor: {old[:100]}")
    source = source.replace(old, new, 1)

original = source
anchor = "            if (isServiceRestartBackoffEnabledLocked(r.packageName)) {\n                r.nextRestartTime = r.mEarliestRestartTime = now + r.restartDelay;"
once(anchor, """            // Optional diagnostic for a disposable guest, never an acceptance build.
            final boolean capturePcFirstPlan = oldPosInRestarting == -1
                    && "app.passengercount".equals(r.packageName)
                    && "app.passengercount.TrackService".equals(r.name.getClassName())
                    && android.os.SystemProperties.getBoolean("debug.pc19.firstplan", false);
            final long pcBaseDelay = r.restartDelay;
            final boolean restartBackoff = isServiceRestartBackoffEnabledLocked(r.packageName);
            int pcMemFactor = -1;
            boolean pcExtraEnabled = false;
            long pcSelectedExtraMs = 0;
            long pcSpacingMs = 0;
            int pcQueueCount = 0;
            long[] pcPendingTimes = null;
            if (restartBackoff) {
                r.nextRestartTime = r.mEarliestRestartTime = now + r.restartDelay;""")
anchor = """                if (mRestartingServices.isEmpty()) {
                    // Apply the extra delay even if it's the only one in the list.
                    final long extraDelay = getExtraRestartTimeInBetweenLocked();"""
once(anchor, """                if (capturePcFirstPlan) {
                    // Under the same AMS lock and before choosing the final timestamp.
                    // The selected extra delay below is the value consumed by the plan.
                    pcExtraEnabled = mAm.mConstants.mEnableExtraServiceRestartDelayOnMemPressure;
                    pcMemFactor = mAm.mAppProfiler.getLastMemoryLevelLocked();
                    pcSelectedExtraMs = pcExtraEnabled
                            ? mAm.mConstants.mExtraServiceRestartDelayOnMemPressure[pcMemFactor] : 0;
                    pcSpacingMs = mAm.mConstants.SERVICE_MIN_RESTART_TIME_BETWEEN;
                    pcQueueCount = mRestartingServices.size();
                    pcPendingTimes = new long[Math.min(pcQueueCount, 64)];
                    for (int j = 0; j < pcPendingTimes.length; j++) {
                        pcPendingTimes[j] = mRestartingServices.get(j).nextRestartTime;
                    }
                }
                if (mRestartingServices.isEmpty()) {
                    // Apply the extra delay even if it's the only one in the list.
                    final long extraDelay = capturePcFirstPlan
                            ? pcSelectedExtraMs : getExtraRestartTimeInBetweenLocked();""")
once("""                    final long restartTimeBetween = getExtraRestartTimeInBetweenLocked()
                            + mAm.mConstants.SERVICE_MIN_RESTART_TIME_BETWEEN;""",
     """                    final long restartTimeBetween = capturePcFirstPlan
                            ? pcSelectedExtraMs + pcSpacingMs : getExtraRestartTimeInBetweenLocked()
                                    + mAm.mConstants.SERVICE_MIN_RESTART_TIME_BETWEEN;""")
anchor = '''                r.nextRestartTime = now + r.restartDelay;
            }
        } else {
            // Persistent processes'''
once(anchor, '''                r.nextRestartTime = now + r.restartDelay;
            }
            if (capturePcFirstPlan) {
                Slog.i(TAG, "PC19_FIRST_PLAN now=" + now + " base=" + pcBaseDelay
                        + " backoff=" + restartBackoff + " mem=" + pcMemFactor
                        + " enabled=" + pcExtraEnabled + " extra=" + pcSelectedExtraMs
                        + " spacing=" + pcSpacingMs + " total=" + pcQueueCount
                        + " queue=" + java.util.Arrays.toString(pcPendingTimes)
                        + " next=" + r.nextRestartTime);
            }
        } else {
            // Persistent processes''')
path = "services/core/java/com/android/server/am/ActiveServices.java"
sys.stdout.writelines(difflib.unified_diff(original.splitlines(keepends=True),
    source.splitlines(keepends=True), "a/" + path, "b/" + path))
