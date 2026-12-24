import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).resolve().parents[1]/'scripts/looper-phase.py';s=importlib.util.spec_from_file_location('lp',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def row(handler,name,count=2,recorded=2):
 return ','.join(map(str,['1000','ActivityManager',handler,name,'false',count,recorded,100,50,50,25,1,1,1,0]))
class Test(unittest.TestCase):
 def test_target(self):
  d=m.parse('Start time: x\n'+','.join(m.HEADER)+'\n'+row('com.android.server.am.ActiveServices$ServiceMap','0x2')+'\n'+row('com.android.server.am.ActivityManagerService$MainHandler','com.android.server.am.OomAdjuster$$ExternalSyntheticLambda1')+'\n'+row('other','0x2'))
  self.assertEqual(d['totalMessages'],6);self.assertEqual(len(d['targetRows']),2);self.assertTrue(d['positiveControl'])
 def test_bad_header(self):
  with self.assertRaises(ValueError):m.parse('unqualified')
 def test_no_control(self):
  self.assertFalse(m.parse(','.join(m.HEADER))['positiveControl'])
 def test_invalid(self):
  self.assertFalse(m.parse(','.join(m.HEADER)+'\n'+row('other','0x2',1,2))['positiveControl'])
 def test_no_fabricated_target(self):
  d=m.parse(','.join(m.HEADER)+'\n'+row('other','0x2'));self.assertEqual(d['targetRows'],[]);self.assertTrue(d['positiveControl'])
if __name__=='__main__':unittest.main()
