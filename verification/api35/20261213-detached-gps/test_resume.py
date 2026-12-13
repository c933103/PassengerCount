import hashlib
import unittest
import resume

WARNING = '<node package="app.passengercount" text="Android denied a tracking restart at TIME."/>'
CARD = '<node package="app.passengercount" text="ZZ-RECOVERY · KMB → Fixture destination"/>'
BUTTON = ('<node package="app.passengercount" text="Resume" class="android.widget.Button" '
          'clickable="true" enabled="true" bounds="[4,20][84,52]"/>')
GPS = b'12-13 08:45:55.000  3987  3987 I PassengerGpsProbe: SYNCED synthetic-resume visible_ns=100 gps_ns=200\n'
DENIAL = (b'12-13 08:39:30.334  3987  3987 E PassengerTrack: Background tracking restart denied; '
          b'interruption saved; reopen the active survey\n')
RECEIPT = dict(outcome="automatic-restart-denied", process="app.passengercount:tracking",
               oldPid="3196", newPid="3987", foreground=False, interleaved=False, comparisonEligible=True,
               fullAbsenceReceiptVerified=True, unexpectedTrigger=-1,
               evidence={"log": {"bytes": len(DENIAL), "sha256": hashlib.sha256(DENIAL).hexdigest()}})

def xml(*n):
    return ("<hierarchy>" + "".join(n) + "</hierarchy>").encode()

class ResumeTests(unittest.TestCase):
    def test_starts_only_after_exact_no_trigger_os_denial(self):
        self.assertTrue(resume.denied_before_view(RECEIPT, DENIAL))
        for diff in ({"unexpectedTrigger": 0}, {"comparisonEligible": False}, {"foreground": True},
                     {"oldPid": "3987"}, {"newPid": "9999"}, {"fullAbsenceReceiptVerified": False}):
            self.assertFalse(resume.denied_before_view(dict(RECEIPT, **diff), DENIAL), diff)
        self.assertFalse(resume.denied_before_view(RECEIPT, DENIAL+b'unknown'))
    def test_targets_the_saved_record_only_when_warning_and_unique_button_visible(self):
        self.assertEqual(resume.resume_button(xml(CARD, WARNING, BUTTON)), (44, 36))
        for n in ((CARD, BUTTON), (WARNING, BUTTON), (CARD, WARNING, BUTTON, BUTTON),
                  (CARD, WARNING, BUTTON.replace('enabled="true"', 'enabled="false"')),
                  (CARD, WARNING, BUTTON.replace('app.passengercount', 'other'))):
            with self.assertRaises(ValueError):
                resume.resume_button(xml(*n))
    def test_click_must_open_actual_count_title_not_only_same_home_card(self):
        self.assertFalse(resume.active_survey(xml(CARD, WARNING, BUTTON)))
        self.assertTrue(resume.active_survey(xml(CARD.replace(' · KMB', ''))))
    def test_requires_exact_log_prefix_correct_post_click_pid_and_fresh_sample(self):
        before = GPS.replace(b"3987", b"1144")
        self.assertEqual(resume.fresh_sample(before, before+GPS, "3987")["locationNs"], 200)
        for start, result, pid in (
            (before, GPS, "3987"), (before, before+GPS, "1234"), (GPS, GPS+GPS, "3987"),
            (before, before+GPS.replace(b"gps_ns=200", b"gps_ns=100"), "3987"),
            (before, before+GPS.replace(b"synthetic-resume", b"other"), "3987"),
        ):
            self.assertIsNone(resume.fresh_sample(start, result, pid))

if __name__ == "__main__":
    unittest.main()
