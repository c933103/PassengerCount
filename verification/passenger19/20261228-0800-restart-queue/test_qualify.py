import unittest
from qualify import classify
def l(t,p,ms):return f"12-28 02:12:{t}   544  2336 W ActivityManager: Scheduling restart of crashed service {p} in {ms}ms for start-requested"
P="app.passengercount.stickyprobe/.DataStickyService"
Q="app.passengercount.queuefixture/.QueueService"
class Qualification(unittest.TestCase):
    def test_positive(self):self.assertTrue(classify("\n".join([l("18.854",Q,1000),l("19.549",P,10305)]),True)["qualified"])
    def test_control(self):self.assertTrue(classify(l("19.549",P,1000),False)["qualified"])
    def test_long_unexplained(self):self.assertFalse(classify(l("19.549",P,10305),True)["qualified"])
    def test_wrong_delta(self):self.assertFalse(classify("\n".join([l("18.854",Q,1000),l("19.549",P,1000)]),True)["qualified"])
    def test_earlier_competitor_expired(self):self.assertFalse(classify("\n".join([l("17.854",Q,1000),l("19.549",P,9305)]),True)["qualified"])
    def test_wrong_other_queue(self):self.assertFalse(classify("\n".join([l("18.700","other/.Service",1000),l("18.854",Q,1000),l("19.549",P,10305)]),True)["qualified"])
    def test_control_contamination(self):self.assertFalse(classify("\n".join([l("18.854",Q,1000),l("19.549",P,1000)]),False)["qualified"])
    def test_duplicate_target(self):self.assertFalse(classify("\n".join([l("18.549",P,1000),l("19.549",P,1000)]),False)["qualified"])
if __name__=="__main__":unittest.main()
