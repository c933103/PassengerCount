import importlib.util,os,tempfile,unittest,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
P=Path(__file__).resolve().parents[1]/'scripts/system-server-profile.py'
spec=importlib.util.spec_from_file_location('prof',P);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
ENV={'GITHUB_REPOSITORY':'c933103/PassengerCount','GITHUB_REF':'refs/heads/diagnostic/passenger19-api35-image-contrast-20261223','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_EVENT_NAME':'push','PASSENGER_SYSTEM_PROFILE':'1','CI':'true','GITHUB_RUN_ID':'123'}
def rec(s='',exit=0):return {'exit':exit,'stdout':s,'stderr':''}
class Test(unittest.TestCase):
 def scenario(self,variant):
    with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,ENV,clear=True):
      a=SimpleNamespace(serial='emulator-5556',adb='adb',out=Path(t),mode='start')
      calls=[];raw=b'*version\n3\n*end\nSLOW'
      def command(adb,serial,args,seconds=10):
        calls.append(args)
        if args[:3]==['shell','getprop','ro.debuggable']:return rec('1\n' if variant!='nondebug' else '0\n')
        if args[:3]==['shell','getprop','ro.build.type']:return rec('userdebug\n')
        if args[:3]==['shell','getprop','ro.build.version.sdk']:return rec('36\n')
        if args==['shell','pidof','system_server']:return rec('999\n' if a.mode=='stop' and variant=='pidchange' else '123\n')
        if args[:4]==['shell','am','profile','start']:
          if variant=='denied':return rec('Permission Denial',1)
          if variant=='unknown':return {'error':'timeout'}
          return rec()
        if args[:4]==['shell','am','profile','stop']:return rec()
        if args[:3]==['shell','stat','-c']:return rec(str(len(raw)))
        if args[0]=='pull':Path(args[2]).write_bytes(raw);return rec()
        return rec()
      with patch.object(m,'call',side_effect=command):
        start=m.main(a);a.mode='stop';stop=m.main(a)
      d=json.loads((a.out/'receipt.json').read_text())
      if variant=='nondebug':
        self.assertEqual(start,2);self.assertFalse(any('profile' in x for x in calls));return
      if variant=='denied':
        self.assertEqual(start,2);self.assertFalse(any('stop' in x for x in calls));return
      if variant=='pidchange':
        self.assertEqual(stop,2);self.assertFalse(any('stop' in x for x in calls));return
      self.assertEqual(stop,0);self.assertEqual(d['outcome'],'trace-retrieved');self.assertEqual(d['trace']['bytes'],len(raw))
      self.assertEqual(start,2 if variant=='unknown' else 0)
 def test_ok(self):self.scenario('ok')
 def test_denial(self):self.scenario('denied')
 def test_non_debuggable(self):self.scenario('nondebug')
 def test_pid_change(self):self.scenario('pidchange')
 def test_timeout(self):self.scenario('unknown')
 def test_wrong_scope(self):
    with patch.dict(os.environ,{**ENV,'GITHUB_REPOSITORY':'other'},clear=True):
      with self.assertRaises(AssertionError):m.scope(SimpleNamespace(serial='emulator-5556'))
if __name__=='__main__':unittest.main()
