import unittest
from event_gate import schedule,death,uid_stop,proc_start
P="app.passengercount.stickyprobe"
Q="app.passengercount.queuefixture/.QueueService"
def e(s):return "12-28 08:15:04.574   546  1163 I "+s
class Gate(unittest.TestCase):
    def test_competitor(self):
        self.assertTrue(schedule(e("am_schedule_service_restart: [0,"+Q+",1000]"),Q,1000))
        self.assertFalse(schedule(e("am_schedule_service_restart: [0,"+Q+",10764]"),Q,1000))
    def test_death_identity(self):
        l=e("am_proc_died: [0,4282,"+P+":tracking,200,4]")
        self.assertTrue(death(l,4282,P+":tracking"));self.assertFalse(death(l,4251,P+":tracking"));self.assertFalse(death(l,4282,P))
    def test_uid_stop(self):
        self.assertTrue(uid_stop(e("am_uid_stopped: 10209"),10209));self.assertFalse(uid_stop(e("am_uid_stopped: 10211"),10209))
    def test_replacement(self):
        l=e("am_proc_start: [0,4731,10209,"+P+":tracking,service,{"+P+"/.DataStickyService}]")
        self.assertTrue(proc_start(l,10209,P+":tracking"));self.assertFalse(proc_start(l,10210,P+":tracking"))
if __name__=="__main__":unittest.main()
