import importlib.util
import pathlib
import subprocess
import unittest
import xml.etree.ElementTree as ET

ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("sticky",ROOT/"scripts/run-sticky-probe.py")
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def line(event,pid=20,null="true",restricted="false",typ=8,exc=""):
    return f"12-25 00:00:00.000  {pid}  {pid} I StickyProbe: {event} pid={pid} nullIntent={null} restricted={restricted} type={typ}{(' exception='+exc) if exc else ''}"
class StickyProbeControls(unittest.TestCase):
    def test_positive(self):
        rows,term=m.parse_outcomes("\n".join([line("ENTER"),line("PROMOTED")]),10,8)
        self.assertEqual(len(rows),2);self.assertEqual(term,[{"outcome":"PROMOTED","pid":20,"restricted":False,"exception":None}])
    def test_denial(self):
        _,t=m.parse_outcomes("\n".join([line("ENTER",restricted="true"),line("DENIED",restricted="true",exc="ForegroundServiceStartNotAllowedException")]),10,8)
        self.assertEqual(t[0]["exception"],"ForegroundServiceStartNotAllowedException");self.assertTrue(t[0]["restricted"])
    def test_mismatched_pid_not_credited(self):
        _,t=m.parse_outcomes("\n".join([line("ENTER",pid=20),line("PROMOTED",pid=21)]),10,8);self.assertEqual(t,[])
    def test_initial_and_old_process_not_credited(self):
        for log in ("\n".join([line("ENTER",pid=10),line("PROMOTED",pid=10)]),"\n".join([line("ENTER",null="false"),line("PROMOTED",null="false")])):
            self.assertEqual(m.parse_outcomes(log,10,8),([],[]))
    def test_no_entry_or_wrong_order(self):
        for log in (line("PROMOTED"),"\n".join([line("PROMOTED"),line("ENTER")])):
            self.assertEqual(m.parse_outcomes(log,10,8)[1],[])
    def test_wrong_type(self):
        self.assertEqual(m.parse_outcomes("\n".join([line("ENTER",typ=1),line("PROMOTED",typ=1)]),10,8),([],[]))
    def test_absence_exact_return_code(self):
        for code,out,err,want in [(1,"","",True),(0,"","",False),(1,"20","",False),(1,"","denied",False),(2,"","",False)]:
            self.assertEqual(m.absence_is_valid(subprocess.CompletedProcess([],code,out,err)),want)
    def test_explicit_appop_and_absence_not_conflated(self):
        for raw,expected in [("RUN_ANY_IN_BACKGROUND: allow; time=+1s ago","allow"),("RUN_ANY_IN_BACKGROUND: default","default"),("RUN_ANY_IN_BACKGROUND: ignore","ignore"),("No operations.\nDefault mode: allow","absent")]:
            self.assertEqual(m.appop_mode(raw),expected)
        self.assertEqual(m.appop_effective("No operations.\nDefault mode: allow"),"allow")
        self.assertEqual(m.appop_effective("RUN_ANY_IN_BACKGROUND: default"),"default")
        with self.assertRaises(ValueError):m.appop_mode("Uid mode: RUN_ANY_IN_BACKGROUND: ignore")
        with self.assertRaises(ValueError):m.appop_mode("Error: bad query")
    def test_fresh_modes_do_not_write_appop(self):
        import inspect
        source=inspect.getsource(m.main)
        self.assertLess(source.index('("fresh-full-no-trigger",False)'),source.index('("split","full-no-trigger","full-trigger")'))
        self.assertIn('probe.run_case(mode,explicit_allow=False,clear=clear)',source)
        self.assertIn('len(cases)==14',source)
        self.assertIn('scenario=scenario_override or mode.removeprefix("fresh-")',inspect.getsource(m.Probe.run_case))
    def test_repeat_dwell_is_matched_and_before_restriction(self):
        import inspect
        source=inspect.getsource(m.main)
        self.assertEqual(source.count('for dwell in (0,10)'),2)
        self.assertLess(source.index('fresh-repeat-'),source.index('allow-repeat-'))
        self.assertLess(source.index('allow-repeat-'),source.index('probe.run_case("restricted")'))
        self.assertIn('if home_dwell:time.sleep(home_dwell)',inspect.getsource(m.Probe.setup))
    def test_pid_validation(self):
        self.assertEqual(m.valid_pid("42\n"),42)
        for bad in ("","1 2","-1","0","2; kill 5"):
            with self.assertRaises(ValueError):m.valid_pid(bad)
    def test_manifest_scope_and_process(self):
        ns="{http://schemas.android.com/apk/res/android}"
        target=ET.parse(ROOT/"tests/sticky-probe/AndroidManifest.xml").getroot()
        helper=ET.parse(ROOT/"tests/sticky-probe/HelperManifest.xml").getroot()
        self.assertNotEqual(target.attrib["package"],helper.attrib["package"])
        self.assertEqual(target.find("uses-sdk").attrib[ns+"targetSdkVersion"],"35")
        svcs=target.findall("application/service");self.assertEqual(len(svcs),2)
        self.assertEqual({r.attrib[ns+"process"] for r in svcs},{":tracking"})
        self.assertEqual({r.attrib[ns+"foregroundServiceType"] for r in svcs},{"location","dataSync"})
        self.assertEqual({r.attrib[ns+"exported"] for r in svcs},{"false"})
        for manifest in (target,helper):
            self.assertNotIn("android.permission.INTERNET",{x.attrib[ns+"name"] for x in manifest.findall("uses-permission")})
if __name__=="__main__":unittest.main()
