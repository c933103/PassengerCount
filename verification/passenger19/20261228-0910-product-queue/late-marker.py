#!/usr/bin/env python3
"""Place the diagnostic queue marker after same-UID teardown and durable fixture write."""
from pathlib import Path
import sys, hashlib
def blob(s):
 b=s.encode();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
root=Path(sys.argv[1])
original=root/'tests/android/JournalLifecycleInstrumentation.java'
p=root/'tests/android-api37-contrast/JournalLifecycleInstrumentation.java'
assert blob(original.read_text())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
base=p.read_text()
assert blob(base)=='3ff0abf880c9632d13a12a1faad401b0fd2f21a7'
old='                if (phase.equals("prepare-race")) {\n                    new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(() ->\n                        Log.i(TAG, "PCIT_QUEUE_PREDEATH pid=" + Process.myPid()), 7400);\n                }\n'
anchor='                    Log.i(TAG, "SIGKILL_AFTER_DETACH " + phase + " pid=" + Process.myPid());'
new='                    if (phase.equals("prepare-race")) {\n                        // Instrumentation-only: queue marker after UI kill and durable fixture write.\n                        // Both cohorts wait identically; original death and acceptance assertions remain.\n                        Log.i(TAG, "PCIT_QUEUE_PREDEATH pid=" + Process.myPid());\n                        android.os.SystemClock.sleep(350);\n                    }\n                    Log.i(TAG, "SIGKILL_AFTER_DETACH " + phase + " pid=" + Process.myPid());'
assert base.count(old)==base.count(anchor)==1
s=base.replace(old,'').replace(anchor,new)
assert blob(s)=='5ff0928ae9a477ab8ee6ae075d7475cfdc17c762'
p.write_text(s)
assert blob(original.read_text())=='12577b5349c3ac3bae348e3858c1ff189010ade8'
(root/'android/build/queue-diagnostic-test-source.txt').write_text(blob(s)+'\n')
