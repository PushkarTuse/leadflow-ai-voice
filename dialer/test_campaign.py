import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from campaign import IST, SCOPE, claim, connect, counters, mark_dispatch, settle, stage, summary


class CampaignTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.sqlite"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.when = datetime(2026, 12, 1, 14, tzinfo=IST)
        self.plan = dict(date="2026-12-01", start="13:00", end="18:00", max_seconds=300,
                         cooldown_seconds=180, target=5, min_user_turns=2, attempt_limit=20,
                         route="reviewed-route", reserve_usd=310675, reserve_inr=220,
                         daily_usd=2500000, daily_inr=4000)
        self.funds = {"usd": 2500000, "inr": 4000}
        self.prospects = []
        for n in range(20):
            phone = f"+91100000{n:04}"
            self.prospects.append(dict(lead_id=str(n), priority=n, business=f"Example {n}",
                                       phone=phone, brief_verified=True,
                                       hours={"1": [["13:00", "18:00"]]},
                                       authorization=dict(phone=phone, scope=SCOPE, evidence_ref="synthetic",
                                                          identity_ref="synthetic", dnc_check_ref="synthetic",
                                                          route="reviewed-route",
                                                          verified_at="2026-11-30T13:00:00+05:30",
                                                          expires_at="2026-12-02T13:00:00+05:30")))

    def setup_campaign(self):
        stage(self.db, "fake", self.plan, self.prospects)

    def claim(self, **kwargs):
        return claim(self.db, "fake", self.when, self.funds, dry_run=True, **kwargs)

    def finish(self, key, outcome, **extra):
        self.when += timedelta(seconds=20)
        result = {"outcome": outcome, "outcome_ref": "mock", "billing_ref": "mock", **extra}
        costs = (10000, 38) if outcome == "human" else (0, 2)
        settle(self.db, key, self.when, result, *costs)
        settle(self.db, key, self.when, result, *costs)

    def test_five_unanswered_then_five_substantive_calls(self):
        self.setup_campaign()
        for index in range(10):
            (key, prospect), _ = self.claim()
            self.assertEqual(prospect["lead_id"], str(index))
            if index < 5:
                self.finish(key, "unanswered")
            else:
                self.finish(key, "human", user_turns=2, sales_topic=True, interested=index == 9)
            self.assertEqual(self.claim()[1], "cooldown" if index != 9 else "conversation_target")
            self.when += timedelta(minutes=3)
        self.assertEqual(self.claim()[1], "conversation_target")
        s = summary(self.db, "fake")
        self.assertEqual([s["counts"][k] for k in ("attempts", "answered", "human", "substantive", "interested")],
                         [10, 5, 5, 5, 1])
        self.assertEqual(s["attempts"][0]["actual_usd"], 0)

    def test_low_credit(self):
        self.setup_campaign()
        self.funds["usd"] = self.plan["reserve_usd"] - 1
        self.assertEqual(self.claim()[1], "insufficient_budget")

    def test_unavailable_opt_out_and_voicemail(self):
        self.prospects[0]["phone"] = None
        self.prospects[2]["phone"] = self.prospects[1]["phone"]
        self.setup_campaign()
        (key, prospect), _ = self.claim()
        self.assertEqual(prospect["lead_id"], "1")
        self.finish(key, "unavailable", opt_out=True)
        self.when += timedelta(minutes=3)
        (key, prospect), _ = self.claim()
        self.assertEqual(prospect["lead_id"], "3")
        self.finish(key, "automated")
        totals = counters(self.db, "fake", self.plan)
        self.assertEqual((totals["automated"], totals["substantive"]), (1, 0))
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM exclusion").fetchone()[0], 1)

    def test_laptop_sleep_restart_and_duplicate_dispatch(self):
        self.setup_campaign()
        (key, _), _ = claim(self.db, "fake", self.when, self.funds)
        mark_dispatch(self.db, key)
        with self.assertRaises(ValueError):
            mark_dispatch(self.db, key)
        self.when += timedelta(hours=7)
        restarted = connect(self.path)
        try:
            self.assertEqual(claim(restarted, "fake", self.when, self.funds)[1], "unresolved_call")
            settle(restarted, key, self.when, dict(outcome="unanswered", outcome_ref="mock"))
            self.assertEqual(claim(restarted, "fake", self.when, self.funds)[1], "campaign_window")
        finally:
            restarted.close()


if __name__ == "__main__":
    unittest.main()
