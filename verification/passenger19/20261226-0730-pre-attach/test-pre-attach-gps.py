import importlib.util,pathlib,unittest
from unittest.mock import patch
p=pathlib.Path(__file__).with_name("pre-attach-gps.py")
spec=importlib.util.spec_from_file_location("witness",p);w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
ID="7218e46e-9712-4c0e-96e1-0a4b8a72addd";NID="8218e46e-9712-4c0e-96e1-0a4b8a72addd"
def line(pid,i,stamp,proof="a"*64):
 return f"12-26 07:00:00.123 {pid} 1 I PCITGpsWitness: survey=pcit-crash-race nativeId={i} tokenProof={proof} timestamp={stamp}\n".encode()
base=line("21",ID,1);new=line("123",NID,2)
class Test(unittest.TestCase):
 def test_new(self):self.assertTrue(w.new_append(base,base+new,"123","21")["tokenProofMatchesOld"])
 def test_rotated(self):self.assertRaises(ValueError,w.new_append,base,new,"123","21")
 def test_duplicate(self):self.assertRaises(ValueError,w.new_append,base,base+line("123",ID,3),"123","21")
 def test_changed_token(self):self.assertRaises(ValueError,w.new_append,base,base+line("123",NID,3,"b"*64),"123","21")
 def test_stale(self):self.assertIsNone(w.new_append(base,base+line("123",NID,1),"123","21"))
 def test_wrong_pid(self):self.assertIsNone(w.new_append(base,base+line("124",NID,2),"123","21"))
 def test_missing_old(self):self.assertRaises(ValueError,w.new_append,b"",new,"123","21")
 def test_positive(self):self.assertEqual(w.restored({"outcome":"foreground-observed-no-trigger","foreground":True,"process":w.PROCESS,"newPid":"123","oldPid":"21"}),("123","21"))
 def test_denial(self):self.assertRaises(ValueError,w.restored,{"outcome":"automatic-restart-denied","foreground":False})
 def test_foreground_scope(self):
  good="  * ServiceRecord{a u0 app.passengercount/.TrackService}\n    app=ProcessRecord{a 123:app.passengercount:tracking/u0a1}\n    isForeground=true\n"
  self.assertTrue(w.fg_owned(good,"123"));self.assertFalse(w.fg_owned(good,"999"))
  self.assertFalse(w.fg_owned(good.replace("isForeground=true","isForeground=false")+"  * ServiceRecord{b u0 other/.Foo}\n    isForeground=true\n","123"))
 def test_pid_change(self):
  with patch.object(w,"adb",return_value=b"999\n"):self.assertRaises(ValueError,w.same_process,"123")
 def test_UI_process(self):
  with patch.object(w,"adb",side_effect=[b"123\n",b"789\n"]):self.assertRaises(ValueError,w.same_process,"123")
 def test_adb_uses_pinned_executable_and_guest_without_path_lookup(self):
  with patch.dict(w.os.environ, {"PCIT_ADB": "/sdk/platform-tools/adb", "PCIT_SERIAL": "emulator-5560"},clear=True):
   result=w.subprocess.CompletedProcess([],0,stdout=b"123\n",stderr=b"")
   with patch.object(w.subprocess,"run",return_value=result) as run:
    self.assertEqual(w.adb("shell","pidof",w.PROCESS),b"123\n")
    run.assert_called_once_with(["/sdk/platform-tools/adb","-s","emulator-5560","shell","pidof",w.PROCESS],capture_output=True,timeout=4)
 def test_bound(self):self.assertRaises(ValueError,w.rows,b"x"*(w.LIMIT+1))
if __name__=="__main__":unittest.main()
