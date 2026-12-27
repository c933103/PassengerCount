import tempfile,unittest
from pathlib import Path
from qualify import qualified,compare,T,H
class Test(unittest.TestCase):
    def fixture(self, root, arm, *, late=False, missing=False, helper_wrong=False, deny=False):
        p=root/arm;p.mkdir()
        active=f"Active foreground apps - user 0:\n  #0: {T}\n    mNumActive=1 mAppOnTop=false\n"
        if (arm=="preseed")!=helper_wrong:active+=f"  #1: {H}\n    mNumActive=1 mAppOnTop=false\n"
        trigger="PCMinimalHelper: ENTRY mode=trigger pid=1001\nPCMinimalHelper: FOREGROUND mode=trigger pid=1001\n"
        start=f"ActivityManager: Start proc 1002:{T}/u0a20 for service\n"
        reset=f"AppOps: Operation not started: uid=10020 pkg={T}(null) op=START_FOREGROUND\n"
        log=f"PCMinimalTarget: SELF_DEATH pid=1000\nActivityManager: Process {T} (pid 1000) has died: prcp FGS\n"
        log += start+trigger if late else (trigger.splitlines()[0]+"\n"+(reset if deny else "")+trigger.splitlines()[1]+"\n"+start)
        log+="PCMinimalTarget: ENTRY pid=1002 recovering=true nullIntent=true flags=0\n"
        if not missing:log+=f"PCMinimalTarget: {'DENIED' if deny else 'FOREGROUND'} pid=1002 recovering=true\n"
        for f,s in {"before.txt":active,"old-pid.txt":"1000\n","absence-exit.txt":"1\n","pid-poll.txt":"","pid-poll.stderr":"","logcat.txt":log,"after.txt":"test","apks.sha256":"same","fingerprint.txt":"same","target-package.txt":"test"}.items():(p/f).write_text(s)
        return p
    def test_pair(self):
        with tempfile.TemporaryDirectory() as x:
            p=Path(x);self.fixture(p,"new-entry",deny=True);self.fixture(p,"preseed")
            self.assertTrue(compare(p)["matchingPreReplacementResetAndDenial"])
    def test_late(self):
        with tempfile.TemporaryDirectory() as x:
            with self.assertRaisesRegex(AssertionError,"precede"):
                qualified(self.fixture(Path(x),"new-entry",late=True),"new-entry")
    def test_missing(self):
        with tempfile.TemporaryDirectory() as x:
            with self.assertRaisesRegex(AssertionError,"ambiguous"):
                qualified(self.fixture(Path(x),"new-entry",missing=True),"new-entry")
    def test_wrong(self):
        with tempfile.TemporaryDirectory() as x:
            with self.assertRaisesRegex(AssertionError,"registration"):
                qualified(self.fixture(Path(x),"preseed",helper_wrong=True),"preseed")
    def test_different_apk(self):
        with tempfile.TemporaryDirectory() as x:
            p=Path(x);self.fixture(p,"new-entry",deny=True);b=self.fixture(p,"preseed");(b/"apks.sha256").write_text("different")
            with self.assertRaisesRegex(AssertionError,"mismatched"):
                compare(p)
if __name__=="__main__":unittest.main()
