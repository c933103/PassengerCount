import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("fgs_event", Path(__file__).with_name("fgs-event.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Events(unittest.TestCase):
    def line(self, kind="stop", name=m.TARGET, reason="STOP_FOREGROUND", uid="0", suffix=""):
        return (f"1797159395.171002 555 591 I am_foreground_service_{kind}: "
                f"[{uid},{name},1,PROC_STATE_TOP,35,35,0,1,4130,1,{reason},8]{suffix}")

    def test_retains_two_distinct_exit_reasons(self):
        events = m.summarize(self.line() + "\n" + self.line(reason="STOP_SERVICE"), 0)["events"]
        self.assertEqual([x["stopReason"] for x in events], ["STOP_FOREGROUND", "STOP_SERVICE"])
        self.assertEqual(events[0]["timestampNs"], 1797159395171002000)

    def test_enter_denial_and_type_not_a_caller(self):
        events = m.summarize(self.line("start", reason="UNKNOWN") + "\n"
                            + self.line("denied", reason="UNKNOWN"), 0)["events"]
        self.assertEqual([x["state"] for x in events], ["ENTER", "DENIED"])
        self.assertNotIn("caller", events[0])
        self.assertEqual(events[1]["emitterPid"], 555)

    def test_reject_other_service_package_user_and_malformed_rows(self):
        for line in (self.line(name=m.TARGET+"Other"), self.line(name="some.other/.TrackService"),
                     self.line(uid="10"), self.line(suffix=" unexpected"),
                     self.line(reason="INVALID"), self.line().replace(",4130,", ",bad,")):
            self.assertEqual(m.summarize(line, 0)["events"], [])

    def test_empty_or_error_remains_inconclusive(self):
        out = m.summarize("", 124)
        self.assertEqual(out["exit"], 124)
        self.assertEqual(out["events"], [])
        self.assertIn("do not exclude", out["inferenceLimit"])


if __name__ == "__main__":
    unittest.main()
