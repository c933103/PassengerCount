import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("verify", Path(__file__).with_name("verify-looper-brackets.py"))
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)
ST = "2026-12-16 02:30:00"

def row(n, uid="-1", target=verify.TARGET, sampled=None, exc=0):
    return ",".join([uid, *target, "false", str(n), str(n if sampled is None else sampled),
                     str(n), str(int(bool(n))), str(n), str(int(bool(n))), "0","0","0",str(exc)])

def read(ms, *rows, start=ST):
    return verify.read_dump("\n".join([f"Start time: {start}", f"On battery time (ms): {ms}",
                                       verify.HEADER,*rows]))

class Tests(unittest.TestCase):
    def test_observed(self):
        v = verify.summarize(read(10), read(20,row(1)), read(30,row(1)), read(40,row(2),row(2,"1000")))
        self.assertEqual([x["completed_delta"] for x in v["trial_rows"]], [1,2])
    def test_zero_bracket_not_failure(self):
        v = verify.summarize(read(10), read(20,row(1)), read(30,row(1)), read(40,row(1)))
        self.assertEqual(v["classification"], "no_dispatch_count_in_bracket")
    def test_failed_control(self):
        with self.assertRaisesRegex(ValueError, "positive control"):
            verify.summarize(read(10), read(20),read(30),read(40))
    def test_no_battery_time(self):
        with self.assertRaisesRegex(ValueError, "on-battery"):
            verify.bracket(read(10),read(10,row(1)))
    def test_missing_row(self):
        with self.assertRaisesRegex(ValueError, "disappeared"):
            verify.bracket(read(10,row(1)),read(20))
    def test_counts_backwards(self):
        with self.assertRaisesRegex(ValueError, "backward"):
            verify.bracket(read(10,row(2)),read(20,row(1)))
    def test_duplicate_row(self):
        with self.assertRaisesRegex(ValueError, "aggregated identity"):
            read(10,row(1),row(1))
    def test_hash_collision(self):
        with self.assertRaisesRegex(ValueError, "collision"):
            read(10,row(1,target=("","","HASH_COLLISION")))
    def test_sampling_drops(self):
        with self.assertRaisesRegex(ValueError, "sampled"):
            read(10,row(2,sampled=1))
    def test_result_exception(self):
        with self.assertRaisesRegex(ValueError, "exception"):
            verify.bracket(read(10),read(20,row(0,exc=1)))
    def test_reset_start(self):
        with self.assertRaisesRegex(ValueError, "reset"):
            verify.bracket(read(10),read(20,row(1),start="2026-12-16 02:31:00"))
    def test_truncated_row(self):
        with self.assertRaisesRegex(ValueError, "row width"):
            read(10,"-1,ActivityManager")

if __name__=="__main__":
    unittest.main()
