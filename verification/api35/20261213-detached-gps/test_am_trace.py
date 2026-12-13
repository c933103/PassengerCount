"""Static trace parser controls; deliberately does not operate an Android device."""
from pathlib import Path
import runpy
import unittest

summarize = runpy.run_path(str(Path(__file__).with_name("am-trace.py")))["summarize"]
TRACE = """TRACE:
# entries-in-buffer/entries-written: 2/2
system_server-532 [001] .... 94.556: tracing_mark_write: I|532|stopForeground(): app.passengercount/.TrackService
system_server-532 [001] .... 94.650: tracing_mark_write: I|532|stopForeground(): app.other/.TrackService
"""


class TraceTests(unittest.TestCase):
    def test_exact_target_and_scope(self):
        doc = summarize(0, 0, TRACE)
        self.assertTrue(doc["ringComplete"])
        self.assertTrue(doc["stopForegroundSeen"])
        self.assertEqual([r["timeAtraceSeconds"] for r in doc["targetEvents"]], ["94.556"])
        self.assertNotIn("app.other", str(doc))

    def test_fail_closed_completeness(self):
        for start, stop, raw in ((0, 124, TRACE), (4, 0, TRACE), (0, 0, ""), (0, 0, TRACE.replace("2/2", "2/9"))):
            self.assertFalse(summarize(start, stop, raw)["ringComplete"])

    def test_other_service_label_is_not_demotion(self):
        raw = TRACE.replace("stopForeground(): app.passengercount", "restart context: app.passengercount")
        self.assertFalse(summarize(0, 0, raw)["stopForegroundSeen"])


if __name__ == "__main__":
    unittest.main()
