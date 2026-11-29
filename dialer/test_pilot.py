import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pilot


class PilotTest(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(self.temp) / "pilot.db"
        self.db = self.enterContext(closing(pilot.connect(self.path)))
        self.now = datetime(2026, 11, 29, 13, 30, tzinfo=timezone.utc)
        self.day = self.now.astimezone(pilot.IST).date()
        self.approval = {key: "synthetic-review" for key in pilot.EVIDENCE}
        self.approval.update(approved_day=self.day.isoformat(), daily_ceiling_paise=500)
        self.approval["approved_phones"] = [f"+91100000000{i}" for i in range(5)]

    @staticmethod
    def row(index=0):
        return {
            "phone": f"+91 100000000{index}", "business_name": "Synthetic Dental Clinic",
            "industry": "dental", "website": "https://example.invalid",
            "observation": "The mock site has an enquiry page.",
            "observation_url": "https://example.invalid/contact", "pitch": "Mock pitch",
            "approval_ref": "mock-pitch-review", "consent_ref": "mock-opt-in",
            "consent_purpose": "automated_promotional_voice", "dnc_clear": True,
            "dnc_check_ref": "mock-dnc-clear",
        }

    def stage(self, i=0, day=None):
        return pilot.enqueue(self.db, self.row(i), day or self.day, 100)

    def test_refuses_unreviewed_and_starts_stopped(self):
        with self.assertRaises(ValueError):
            pilot.enqueue(self.db, {"phone": "+911000000000"}, self.day, 100)
        self.stage()
        self.assertIsNone(pilot.reserve(self.db, self.now, self.approval))
        pilot.set_stop(self.db, False)
        for key in pilot.EVIDENCE:
            self.assertIsNone(pilot.reserve(self.db, self.now, self.approval | {key: ""}))
        self.assertIsNone(pilot.reserve(
            self.db, self.now, self.approval | {"approved_phones": ["+911000000009"]}
        ))

    def test_five_daily_one_in_flight_persistent_no_retry(self):
        for i in range(6):
            self.stage(i)
        self.assertFalse(self.stage(0))
        pilot.set_stop(self.db, False)
        with closing(pilot.connect(self.path)) as second_worker:
            for i in range(5):
                claimed = pilot.reserve(self.db, self.now, self.approval)
                self.assertEqual(claimed["phone"], f"+91100000000{i}")
                self.assertIsNone(pilot.reserve(second_worker, self.now, self.approval))
                pilot.complete_mock(second_worker, claimed["phone"], "mock_no_answer")
            self.assertIsNone(pilot.reserve(
                second_worker, self.now, self.approval | {
                    "daily_ceiling_paise": 1000, "approved_phones": ["+911000000005"],
                }
            ))
            self.assertEqual(second_worker.execute("SELECT count(*) FROM attempts").fetchone()[0], 5)

    def test_window_cap_no_carry_forward_and_stop(self):
        self.stage()
        self.stage(1)
        pilot.set_stop(self.db, False)
        for delta in (timedelta(minutes=-1), timedelta(minutes=118), timedelta(hours=2)):
            self.assertIsNone(pilot.reserve(self.db, self.now + delta, self.approval))
        self.assertIsNone(pilot.reserve(self.db, self.now, self.approval | {"daily_ceiling_paise": 99}))
        attempt = pilot.reserve(self.db, self.now, self.approval)
        self.assertEqual(datetime.fromisoformat(attempt["deadline"]) - self.now, timedelta(minutes=3))
        pilot.complete_mock(self.db, attempt["phone"], "mock_connected")
        tomorrow = self.now + timedelta(days=1)
        self.assertIsNone(pilot.reserve(self.db, tomorrow, self.approval | {
            "approved_day": tomorrow.astimezone(pilot.IST).date().isoformat()
        }))
        pilot.set_stop(self.db, True)
        self.assertIsNone(pilot.reserve(self.db, self.now, self.approval))

    def test_callback_import_restart_opt_out_and_replay(self):
        self.stage()
        phone = self.row()["phone"]
        outcome = {
            "outbound": True, "outcome": "callback_requested", "do_not_call": False,
            "callback": {
                "consent": True, "time_preference_confirmed": True,
                "preferred_time_ist": "Monday 3–4 PM IST",
            },
        }
        for _ in range(2):
            pilot.reconcile_callback(self.db, "mock-1", phone, outcome, "Pushkar Tuse")
        with closing(pilot.connect(self.path)) as second_worker:
            self.assertEqual(second_worker.execute("SELECT count(*) FROM callbacks").fetchone()[0], 1)
            pilot.reconcile_callback(
                second_worker, "mock-2", phone, outcome | {"do_not_call": True}, "Pushkar Tuse"
            )
        pilot.reconcile_callback(self.db, "mock-stale", phone, outcome, "Aditya Achuthan")
        self.assertEqual(
            [row[0] for row in self.db.execute("SELECT status FROM callbacks")], ["cancelled"]
        )
        pilot.set_stop(self.db, False)
        self.assertIsNone(pilot.reserve(self.db, self.now, self.approval))


if __name__ == "__main__":
    unittest.main()
