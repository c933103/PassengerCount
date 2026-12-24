import importlib.util, pathlib, unittest, subprocess, tempfile
root=pathlib.Path(__file__).resolve().parent
# Local and repo layouts.
script=root if (root/'fgs-observe.py').exists() else root.parent/'scripts'
def module(name):
 spec=importlib.util.spec_from_file_location(name,script/(name+'.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
o=module('fgs-observe');p=module('prepare-fgs-observation')
def atom(state=1,name=o.SERVICE,reason=12):
 return o.data(60,o.num(1,12345)+o.data(2,name)+o.num(3,state)+o.num(5,reason)+o.num(33,reason)+o.num(37,1))
def event(a=atom(),ts=100):
 return o.num(1,ts)+o.data(2,a)
def report(items,id=o.CONFIG,metric=o.METRIC):
 return o.data(1,o.num(1,2000)+o.num(2,id))+o.data(2,o.data(1,o.num(1,metric)+o.data(4,b''.join(o.data(1,x) for x in items))))
class Test(unittest.TestCase):
 def test_config(self):
  c=o.config();self.assertEqual(o.one(c,1),o.CONFIG);self.assertEqual(o.one(c,12),b'AID_SYSTEM');self.assertEqual(o.one(c,15),900);self.assertEqual(o.one(c,16),0)
  m=o.one(o.one(c,7),2);self.assertEqual(o.one(m,1),60);self.assertEqual(o.one(o.one(m,2),4),o.SERVICE.encode())
 def test_direct_and_aggregate(self):
  r=o.decode_report(report([event(atom(3,reason=-1),300),o.data(4,o.data(1,atom())+o.num(2,100)+o.data(2,o.vi(200)))]))
  self.assertEqual([row['elapsedNs'] for row in r],[100,200,300]);self.assertEqual([row['startNoBinding'] for row in r],[12,12,-1])
 def test_fail_closed(self):
  for b in (report([event(atom(name='unrelated'))]),report([event()],id=2),report([event()],metric=3),report([event(ts=0)]),report([event(atom(state=0))]),report([event()])[:-1],report([event()+o.data(2,atom())])):
   with self.assertRaises(ValueError):o.decode_report(b)
 def test_events(self):
  lines=o.event_filter('am_foreground_service_start: app.passengercount/.TrackService\nam_foreground_service_stop: unrelated\nam_foreground_service_denied: app.passengercount/.TrackService\nother app.passengercount/.TrackService')
  self.assertEqual(len(lines),2)
 def test_lifecycle_and_threads_exact_scope(self):
  data="""  1000.001 558 591 I am_uid_stopped: 10209
  1000.002 558 591 I am_uid_stopped: 102090
  1000.004 558 592 I am_proc_start: [0,6757,10209,app.passengercount:tracking,service,test]
  1000.005 558 592 I am_proc_start: [0,6758,10209,app.passengercount.tests,service,test]
  1000.006 558 592 I am_proc_died: [0,6535,app.passengercount:tracking,4,5]
  1000.007 558 592 I am_proc_start: [0,6757,102090,app.passengercount:tracking,service,test]
  1000.008 558 592 I other: [10209]\n  1000.009 558 592 I am_uid_state_changed: [10209,3,20,4,0,127,0,gone]"""
  got=o.lifecycle_filter(data,10209);self.assertEqual([x['tag'] for x in got],['am_uid_stopped','am_proc_start','am_proc_died','am_uid_state_changed']);self.assertEqual(got[0]['tid'],591)
  self.assertEqual(o.thread_filter('PID TID NAME\n558 591 ActivityManager\n558 592 android.ui\n559 591 wrong\n',558),[{'pid':558,'tid':591,'name':'ActivityManager'},{'pid':558,'tid':592,'name':'android.ui'}])
 def test_thread_name_qualification(self):
  self.assertFalse(o.thread_qualified(o.thread_filter('PID TID NAME\n556 556 system_server\n556 587 system_server',556),556))
  self.assertFalse(o.thread_qualified(o.thread_filter('PID TID CMD\n556 587 ActivityManager\n556 588 ActivityManager',556),556))
  self.assertTrue(o.thread_qualified(o.thread_filter('PID TID CMD\n556 556 system_server\n556 587 ActivityManager\n556 908 binder:556_5',556),556))
 def test_adapter(self):
  s='EMU_PID= GPS_PID= LOG_PID= PLATFORM_PREFLIGHT_READY=0\n  # On a bounded control timeout\nadb logcat -v threadtime > "$OUT/logcat-live.txt" 2>&1 & LOG_PID=$!\noriginal gate\n  restart_race split\n  OUT=$original_out\n  restart_race\n'
  t=p.render(s);self.assertIn('original gate\n',t);self.assertEqual(t.count('fgs-observe.py'),2);self.assertIn('original exit=$code retained',t);self.assertEqual(t.count('looper-phase.py'),5);self.assertEqual(t.count('  restart_race split\n'),1);self.assertEqual(t.count('  restart_race\n'),1);self.assertLess(t.index('looper-phase.py" split-before'),t.index('  restart_race split\n'));self.assertLess(t.index('looper-phase.py" full-before'),t.index('  restart_race\n'))
  with self.assertRaises(ValueError):p.render(s+s)
  with self.assertRaises(ValueError):p.render(s.replace('  restart_race split\n',''))
if __name__=='__main__':unittest.main()
