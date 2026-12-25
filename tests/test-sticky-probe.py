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
    def test_default_sweep_before_policy_write(self):
        import inspect
        source=inspect.getsource(m.main)
        self.assertLess(source.index('sequences='),source.index('probe.run_case("restricted")'))
        self.assertIn('explicit_allow=False',source)
        self.assertIn('len(cases)==20',source)
        self.assertIn('scenario=scenario_override or mode.removeprefix("fresh-")',inspect.getsource(m.Probe.run_case))
    def test_non_top_is_state_based_and_before_kill(self):
        import inspect
        source=inspect.getsource(m.Probe.run_case)
        self.assertIn('if t["onTop"]:return None',source)
        self.assertIn('self.wait(target_not_top,8,step=.15)',source)
        self.assertLess(source.index('self.wait(target_not_top,8'),source.index('rec["kill_begin_ns"]'))
        self.assertIn('scenario=="restricted"',source)
        self.assertIn('before-kill-global-services-%02d',source)
    def test_prewarm_does_not_enter_foreground(self):
        import inspect
        source=(ROOT/"tests/sticky-probe/HelperActivity.java").read_text()
        self.assertIn("extends Activity",source)
        self.assertIn("HELPER PREWARM",source)
        self.assertNotIn("startForeground",source)
        self.assertNotIn("startService",source)
        self.assertIn('HELPER+"/.HelperActivity"',inspect.getsource(m.Probe.setup))
        self.assertNotIn('"startservice"',inspect.getsource(m.Probe.setup))
    def test_actual_active_foreground_apps(self):
        raw="ACTIVITY MANAGER SERVICES (dumpsys activity services)\nActive foreground apps - user 0:\n  #2: "+m.PKG+"\n    mNumActive=1 mAppOnTop=false mShownWhileTop=true\n  #1: "+m.HELPER+"\n    mNumActive=1 mAppOnTop=true\n"
        self.assertEqual(m.active_fg_apps(raw),{m.PKG:{"active":1,"onTop":False},m.HELPER:{"active":1,"onTop":True}})
        with self.assertRaises(ValueError):m.active_fg_apps("error")
    def test_sweep_overlap_derived_from_guest_events(self):
        def log(ms,event):
            return f"12-25 00:00:00.{ms:03}  562  580 I {event}"
        events=[log(10,"am_proc_died: [0,10,"+m.PKG+",700,15]"),
                log(20,"am_proc_died: [0,11,"+m.TRACK+",200,4]"),
                log(21,"am_uid_stopped: 10209"),
                log(25,"am_foreground_service_start: [0,"+m.HELPER+"/.HelperService,1,PROC_STATE_TOP]"),
                log(30,"am_foreground_service_stop: [0,"+m.PKG+"/.LocationStickyService,1,PROC_STATE_TOP]"),
                log(40,"am_proc_start: [0,12,10209,"+m.TRACK+",service,{x}]")]
        w=m.event_witness("\n".join(events),11,10,12,10209)
        self.assertTrue(w["qualified"] and w["uidStopDuringAbsence"] and w["helperStartedDuringAbsence"] and w["foregroundStopDuringAbsence"])
        self.assertEqual(w["absenceMs"],20.0)
        self.assertEqual(w["foregroundStopOffsetsMs"],[10.0])
        events[3]=log(45,"am_foreground_service_start: [0,"+m.HELPER+"/.HelperService,1,PROC_STATE_TOP]")
        self.assertFalse(m.event_witness("\n".join(events),11,10,12,10209)["helperStartedDuringAbsence"])
        self.assertFalse(m.event_witness("\n".join(events[1:]),11,10,12,10209)["qualified"])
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
