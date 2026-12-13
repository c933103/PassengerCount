import os
import tempfile
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
import probe

PROOF = dict(outcome="foreground-restored", foreground=True, interleaved=True,
             process="app.passengercount:tracking", oldPid="41", newPid="42")
DEATH = "ActivityManager: Process app.passengercount:tracking (pid 41) has died:"
START = ("ActivityManager: Start proc 42:app.passengercount:tracking/u0a2 for service "
         "{app.passengercount/app.passengercount.TrackService}")
GPS = "12-13 06:12:35.123    42    42 I PassengerGpsProbe: SYNCED synthetic-race sticky_ns=100 gps_ns=200"

class ProbeTest(unittest.TestCase):
    def test_observes_only_after_old_death_new_service_and_fresh_gps(self):
        self.assertEqual(probe.inspect(PROOF, [DEATH, START, GPS]), {
            "outcome": "fresh-synthetic-gps-synced-before-reattach",
            "newPid": "42", "stickyElapsedNs": 100, "gpsElapsedNs": 200})
    def test_rejects_stale_wrong_pid_wrong_journal_or_out_of_order(self):
        for lines in ([DEATH, START, GPS.replace("gps_ns=200", "gps_ns=100")],
                      [DEATH, START, GPS.replace("gps_ns=200", "gps_ns=10")],
                      [DEATH, START, GPS.replace("    42    42", "    43    43")],
                      [DEATH, START, GPS.replace("synthetic-race", "different")],
                      [GPS, DEATH, START], [DEATH, GPS, START], [START, GPS]):
            self.assertIsNone(probe.inspect(PROOF, lines))
    def test_rejects_policy_denial_or_absent_foreground_even_with_marker(self):
        for changes in (dict(outcome="automatic-restart-denied"), dict(foreground=False),
                        dict(interleaved=False), dict(process="app.passengercount"),
                        dict(newPid="41"), dict(newPid=True)):
            self.assertIsNone(probe.inspect(dict(PROOF, **changes), [DEATH, START, GPS]))
    def test_rejects_ui_restart_replacement_death_and_ambiguous_pid(self):
        for extra in ("ActivityManager: Start proc 45:app.passengercount/u0a2 for activity",
                      "ActivityManager: Process app.passengercount:tracking (pid 42) has died:",
                      "ActivityManager: Start proc 46:app.passengercount:tracking/u0a2 for service"):
            self.assertIsNone(probe.inspect(PROOF, [DEATH, START, GPS, extra]))
    def test_control_requires_bound_pair_and_no_helper(self):
        control = dict(PROOF, outcome="foreground-observed-no-trigger", interleaved=False,
                       comparisonEligible=True, fullAbsenceReceiptVerified=True, unexpectedTrigger=-1,
                       pairProvenance={"status": "matching-exact-receipts"},
                       comparisonTiming={"status": "host-deadline-targeted-not-equivalent"})
        lines = [DEATH, START, GPS]
        self.assertIsNotNone(probe.inspect(control, lines, control=True))
        self.assertIsNone(probe.inspect(control, lines))
        self.assertIsNone(probe.inspect(PROOF, lines, control=True))
        self.assertIsNone(probe.inspect(control, lines + ["PassengerRaceTrigger: RACE_TRIGGER_ENTER"], control=True))
        for broken in (dict(comparisonEligible=False), dict(fullAbsenceReceiptVerified=False),
                       dict(pairProvenance={}), dict(comparisonTiming={}), dict(unexpectedTrigger=0)):
            self.assertIsNone(probe.inspect(dict(control, **broken), lines, control=True))

    def test_late_helper_requires_a_newer_sample_and_the_same_detached_pid(self):
        before = dict(outcome="fresh-synthetic-gps-synced-before-reattach",
                      newPid="42", stickyElapsedNs=100, gpsElapsedNs=200)
        enter = "PassengerRaceTrigger: RACE_TRIGGER_ENTER pid=55 uid=10210"
        helper = "12-13 06:12:35.145    55    55 I PassengerRaceTrigger: RACE_TRIGGER_FOREGROUND pid=55 uid=10210 elapsed_ns=230"
        new = GPS.replace("gps_ns=200", "gps_ns=270")
        self.assertEqual(probe.inspect_late(before, [GPS, enter, helper, new]), {
            "outcome":"fresh-synthetic-gps-after-late-helper", "newPid":"42",
            "stickyElapsedNs":100, "firstGpsElapsedNs":200, "helperPid":"55",
            "helperElapsedNs":230, "gpsElapsedNs":270})
        for lines in ([enter, GPS, helper, new], [GPS, enter, new, helper],
                      [GPS, enter, helper, GPS], [GPS, enter, helper, new.replace("42    42", "43    43")],
                      [GPS, enter, helper, new.replace("gps_ns=270","gps_ns=230")],
                      [GPS, enter, helper, new.replace("sticky_ns=100", "sticky_ns=110")],
                      [GPS, enter, helper, helper, new], [GPS, enter, helper.replace("pid=55","pid=42"), new],
                      [GPS, "ActivityManager: Start proc 99:app.passengercount/u0a2 for activity", enter, helper, new],
                      [GPS, enter, helper, "ActivityManager: Process app.passengercount:tracking (pid 42) has died:", new]):
            self.assertIsNone(probe.inspect_late(before, lines), lines)
        self.assertIsNone(probe.inspect_late(dict(before,outcome="automatic-restart-denied"), [GPS, enter, helper, new]))

    def test_original_idle_observation_is_saved_before_optional_late_action(self):
        text = (Path(__file__).resolve().parents[3] / "scripts/android-restart-race.sh").read_text()
        tail = text.split('mv "$OUT/detached-gps.tmp"',1)[1]
        self.assertLess(tail.index('> "$OUT/race-result.txt"'),tail.index('race_late_helper "$component"'))
        self.assertIn('|| late_code=$?',tail)
        self.assertLess(tail.index('detached-late-helper-exit-code.txt'),tail.index('return 0'))

    def test_snapshot_keeps_observer_tags_and_native_failure(self):
        script = Path(__file__).resolve().parents[3] / "scripts/android-restart-race.sh"
        with tempfile.TemporaryDirectory() as tmp:
            out = str(Path(tmp) / "capture")
            def run(flag, rc):
                return subprocess.run(
                    ["bash","-c",
                     'source "$1"; adb(){ printf "%s\n" "$@"; return "$ADB_FIXTURE_RC"; }; '
                     'race_capture_logcat "$2"',
                     "--",str(script),out], text=True, capture_output=True, check=False,
                    env=dict(os.environ,PASSENGER_DETACHED_GPS_PROBE=flag,ADB_FIXTURE_RC=str(rc)))
            plain = run("0",0)
            self.assertEqual(plain.returncode,0,plain.stderr)
            self.assertEqual(Path(out).read_text().splitlines(), ["logcat","-d","-v","threadtime"])
            scoped = run("1",0)
            self.assertEqual(scoped.returncode,0,scoped.stderr)
            self.assertEqual(Path(out).read_text().splitlines(), [
                "logcat","-d","-v","threadtime","ActivityManager:V","AppOps:V","PassengerTrack:V",
                "PassengerJournalTest:V","PassengerRaceTrigger:V","PassengerGpsProbe:V","*:S"])
            failed = run("1",255)
            self.assertEqual(failed.returncode,2)
            self.assertEqual(Path(out+".exit-code.txt").read_text().strip(),"255")

    def test_release_source_untouched_and_instrument_only_after_sync(self):
        src = Path(__file__).resolve().parents[3] / "android/src/app/passengercount/TrackService.java"
        before = src.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "TrackService.java"
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError): probe.main(["instrument", str(src), str(out)])
            self.assertFalse(out.exists())
            allowed = dict(CI="true", PASSENGER_RESTART_RACE="1", PASSENGER_RESTART_RACE_ONLY="1",
                           PASSENGER_DETACHED_GPS_PROBE="1")
            with patch.dict(os.environ, dict(allowed, PASSENGER_RESTART_NO_TRIGGER="1"), clear=True):
                with self.assertRaises(ValueError): probe.main(["instrument", str(src), str(out)])
            with patch.dict(os.environ, allowed, clear=True):
                self.assertEqual(probe.main(["instrument", str(src), str(out)]), 0)
                with self.assertRaises(OSError): probe.main(["instrument", str(src), str(out)])
            java = out.read_text()
            self.assertIn('intent == null && "pcit-crash-race".equals(requested.id)', java)
            self.assertIn('LocationManager.GPS_PROVIDER.equals(location.getProvider())', java)
            self.assertLess(java.index("out.getFD().sync()"), java.index("SYNCED synthetic-race"))
            self.assertEqual(src.read_bytes(), before)
            self.assertNotIn(b"PassengerGpsProbe", before)

if __name__ == "__main__":
    unittest.main()
