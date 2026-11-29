import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import scheduled_call


class ScheduledCallGuards(unittest.TestCase):
    def run_at(self, when, root):
        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return when

        return patch.multiple(scheduled_call, datetime=Clock, ROOT=root, NUMBER="+911000000001", STATE=root / "attempt.json")

    def test_early_and_late_never_call(self):
        for when in [scheduled_call.TARGET.replace(hour=22),
                     scheduled_call.TARGET.replace(day=29),
                     scheduled_call.TARGET.replace(minute=36)]:
            with tempfile.TemporaryDirectory() as tmp, self.run_at(when, Path(tmp)), patch.object(scheduled_call, "make_call") as call, patch("sys.argv", ["scheduled_call.py"]):
                with self.assertRaises(SystemExit):
                    scheduled_call.main()
                call.assert_not_called()

    def test_incomplete_setup_never_calls(self):
        with tempfile.TemporaryDirectory() as tmp, self.run_at(scheduled_call.TARGET, Path(tmp)), patch.object(scheduled_call, "make_call") as call, patch("sys.argv", ["scheduled_call.py"]):
            with self.assertRaises(SystemExit):
                scheduled_call.main()
            call.assert_not_called()

    def test_duplicate_attempt_never_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "SETUP_STATUS.md").write_text("Setup status: READY")
            (root / "attempt.json").write_text("already attempted")
            with self.run_at(scheduled_call.TARGET, root), patch.object(scheduled_call, "make_call") as call, patch("sys.argv", ["scheduled_call.py"]):
                with self.assertRaises(SystemExit):
                    scheduled_call.main()
                call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
