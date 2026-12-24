import importlib.util, pathlib, unittest, tempfile, json, hashlib
from unittest.mock import patch
from types import SimpleNamespace
p=pathlib.Path(__file__).resolve().parents[1]/'scripts/looper-phase.py';s=importlib.util.spec_from_file_location('lp',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def row(handler,name,count=2,recorded=2,thread='Other'):
 return ','.join(map(str,['1000',thread,handler,name,'false',count,recorded,100,50,50,25,1,1,1,0]))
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
 def test_overflow_invalidates_negative_inference(self):
  d=m.parse('Start time: a\n'+','.join(m.HEADER)+'\n'+row('other','OVERFLOW',10,10))
  self.assertEqual(d['specialCounts'],{'OVERFLOW':10});self.assertFalse(d['positiveControl'])
 def test_collision_invalidates_negative_inference(self):
  d=m.parse(','.join(m.HEADER)+'\n'+row('other','HASH_COLLISION',3,3))
  self.assertEqual(d['specialCounts'],{'HASH_COLLISION':3});self.assertFalse(d['positiveControl'])
 def test_all_main_handler_and_activity_manager_callback_rows(self):
  d=m.parse(','.join(m.HEADER)+'\n'+row('com.android.server.am.ActivityManagerService$MainHandler','PooledLambda')+'\n'+row('other','unnamed',thread='ActivityManager'))
  self.assertEqual(len(d['targetRows']),2);self.assertTrue(d['positiveControl'])
 def test_reset_and_raw_receipt(self):
  before='Start time: a\n'+','.join(m.HEADER)+'\n'+row('other','OVERFLOW',500,500)+'\n'
  after='Start time: b\n'+','.join(m.HEADER)+'\n'+row('other','0x3',1,1)+'\n'
  result=lambda out,code=0:SimpleNamespace(returncode=code,stdout=out,stderr='')
  with tempfile.TemporaryDirectory() as d, patch.object(m.subprocess,'run',side_effect=[result(before),result(''),result(after)]) as run:
   root=pathlib.Path(d);self.assertEqual(m.run('full-before','adb','emulator-5556',root),0)
   self.assertEqual(run.call_args_list[1].args[0][-3:],['cmd','looper_stats','reset'])
   r=json.loads((root/'full-before.json').read_text());self.assertTrue(r['resetQualified'])
   self.assertEqual(r['raw']['sha256'],hashlib.sha256(after.encode()).hexdigest())
   self.assertEqual((root/'full-before-pre-reset.csv').read_text(),before)
 def test_reset_failure_and_unparsed_prior_are_not_qualified(self):
  raw='Start time: a\n'+','.join(m.HEADER)+'\n'+row('other','0x3',1,1)+'\n'
  result=lambda out,code=0:SimpleNamespace(returncode=code,stdout=out,stderr='')
  for prior,reset in [(raw,1),('invalid',0)]:
   with tempfile.TemporaryDirectory() as d, patch.object(m.subprocess,'run',side_effect=[result(prior),result('',reset),result(raw)]):
    self.assertEqual(m.run('split-before','adb','emulator-5556',pathlib.Path(d)),2)
 def test_restore_and_raw_postphase(self):
  raw='Start time: a\n'+','.join(m.HEADER)+'\n'+row('other','0x3',1,1)+'\n'
  result=lambda out,code=0:SimpleNamespace(returncode=code,stdout=out,stderr='')
  with tempfile.TemporaryDirectory() as d, patch.object(m.subprocess,'run',side_effect=[result(raw),result('Deleted 1 rows'),result('null\n')]) as run:
   root=pathlib.Path(d);(root/'original.json').write_text(json.dumps({'exit':0,'stdout':'null\n'}))
   self.assertEqual(m.run('finish','adb','emulator-5556',root),0)
   self.assertEqual(run.call_args_list[1].args[0][-4:],['settings','delete','global','looper_stats'])
   self.assertTrue(json.loads((root/'finish.json').read_text())['restored'])
if __name__=='__main__':unittest.main()
