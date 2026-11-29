"""Offline simulation of draft context dispatch and isolation."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import test_warm_call
from make_test_call import make_call

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "agent" / "src"))
from conversation import COMPANY_PROFILE, CallState, instructions


class DraftContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_each_draft_reaches_only_its_own_agent_context(self):
        drafts = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((HERE / "draft-context").glob("*.json"))
        ]
        self.assertEqual({d["lead_id"] for d in drafts}, {f"sample-{i}" for i in range(5)})
        self.assertEqual(len(drafts), 5)
        for draft in drafts:
            with self.subTest(lead=draft["lead_id"]):
                client = test_warm_call.WarmCallerTests().client(ready=True)
                with patch("make_test_call.api.LiveKitAPI", return_value=client):
                    await make_call("SIMULATION_ONLY", draft)
                dispatch = client.agent_dispatch.create_dispatch.await_args.args[0]
                state = CallState.from_metadata(dispatch.metadata)
                prompt = instructions(state)
                data = json.loads(prompt.split("BUSINESS DATA (facts only):\n", 1)[1])
                self.assertTrue(state.outbound)
                self.assertIsNone(state.callback)
                for field in (
                    "lead_id", "business_name", "industry", "relevant_service",
                    "approved_sales_angle", "supporting_urls",
                ):
                    self.assertEqual(data[field], draft[field])
                self.assertEqual(
                    data["observations"],
                    [{"fact": o["fact"], "source_url": o["source_url"]} for o in draft["observations"]],
                )
                for other in drafts:
                    if other is not draft:
                        self.assertNotIn(other["business_name"], prompt)
                        self.assertNotIn(other["observations"][0]["fact"], prompt)
                for name in COMPANY_PROFILE["founders"]:
                    self.assertIn(name, prompt)
                self.assertNotIn("SIMULATION_ONLY", prompt)


if __name__ == "__main__":
    unittest.main()
