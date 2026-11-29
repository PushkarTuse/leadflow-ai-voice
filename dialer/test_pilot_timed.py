import asyncio
import sqlite3
import tempfile
import unittest
from copy import deepcopy
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from livekit import api
import pilot
import pilot_timed as timed


DRAFT = timed.ROOT / "pilot-2026-11-29.draft.json"
REVISED = timed.ROOT / "pilot-2026-11-29-revised.draft.json"


class Clock:
    def __init__(self, when):
        self.now = when

    def __call__(self):
        return self.now

    async def sleep(self, seconds):
        self.now += timedelta(seconds=seconds)


class MockTransport:
    def __init__(self, db, clock):
        self.db = db
        self.clock = clock
        self.events = []
        self.stop_on_dial = False
        self.fail_to_remove = False

    async def warm(self, room, context):
        self.events.append(("warm", context["lead_id"]))

    async def dial(self, room, slot, approval):
        self.events.append(("dial", slot["phone"], self.clock(), approval["trunk_id"]))
        if self.stop_on_dial:
            pilot.set_stop(self.db, True)
            await asyncio.Future()
        return {"participant_id": "mock"}

    async def until_disconnect(self, room):
        return "disconnected"

    async def remove(self, room):
        self.events.append(("remove", room))
        if self.fail_to_remove:
            raise OSError("mock failure")


class TimedPilotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db_path = Path(temp.name) / "pilot.sqlite3"
        self.db = timed.connect(self.db_path)
        self.addCleanup(self.db.close)
        self.batch = timed.load_batch(DRAFT)
        self.slot = self.batch["slots"][0]
        self.when = timed.read_time(self.slot["at"])
        self.clock = Clock(self.when - timedelta(seconds=3))
        self.transport = MockTransport(self.db, self.clock)
        self.approval = {
            **dict.fromkeys(timed.ROUTE_CHECKS, "mock-reviewed-reference"),
            "batch_hash": timed.digest(self.batch),
            "agent_version": timed.VERSION,
            "trunk_id": "ST_FakeApproved",
            "carrier_address": "test.sip.vobiz.ai",
            "caller_id": "+911400000000",
            "balances_checked_at": (self.when - timedelta(minutes=5)).isoformat(),
            "approval_expires_at": (self.when + timedelta(minutes=45)).isoformat(),
            "cost": {
                "max_per_attempt": {"inr_paise": 130, "usd_micros": 170_000},
                "batch_cap": {"inr_paise": 650, "usd_micros": 850_000},
                "spendable_balance": {"inr_paise": 700, "usd_micros": 900_000},
            },
            "recipient_evidence": {
                slot["lead_id"]: {
                    "phone": slot["phone"],
                    "scope": "automated promotional voice",
                    "agreed_at": (self.when - timedelta(days=1)).isoformat(),
                    **dict.fromkeys(
                        ("method", "evidence_ref", "recipient_identity_ref", "dnd_check_ref", "pitch_approval_ref"),
                        "mock-reference",
                    ),
                }
                for slot in self.batch["slots"]
            },
        }
        timed.stage(self.db, self.batch)

    def status(self):
        return self.db.execute(
            "SELECT status FROM timed_pilot_slots WHERE id=?", (self.slot["id"],),
        ).fetchone()[0]

    async def attempt(self):
        await timed.execute_slot(
            self.db, self.batch, self.slot, self.approval, self.transport, self.clock, self.clock.sleep,
        )

    async def test_default_disabled_and_dnc(self):
        await self.attempt()
        self.assertEqual(self.status(), "draft")
        pilot.set_stop(self.db, False)
        await self.attempt()
        self.assertEqual(self.transport.events, [])
        timed.arm(self.db, self.batch, self.approval, self.clock())
        with self.db:
            self.db.execute("INSERT INTO dnc VALUES (?)", (self.slot["phone"],))
        await self.attempt()
        self.assertEqual(self.transport.events, [])

    async def test_exact_start_then_persistent_duplicate_prevention(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        await self.attempt()
        self.assertEqual(self.transport.events[1], ("dial", self.slot["phone"], self.when, "ST_FakeApproved"))
        self.assertEqual(self.status(), "disconnected")
        reopened = timed.connect(self.db_path)
        try:
            timed.stage(reopened, self.batch)
            self.assertIsNone(timed.claim(reopened, self.batch, self.slot, self.approval, self.when))
        finally:
            reopened.close()

    async def test_early_late_and_following_day_never_dial(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        for delta in (timedelta(seconds=-46), timedelta(seconds=1), timedelta(days=1)):
            self.clock.now = self.when + delta
            with self.subTest(delta=delta):
                if delta.days == 1:
                    with self.assertRaises(ValueError):
                        await self.attempt()
                else:
                    await self.attempt()
        self.assertEqual(self.transport.events, [])

    async def test_stop_during_sip_hangs_up_without_retry(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        self.transport.stop_on_dial = True
        await self.attempt()
        self.assertEqual(self.status(), "stopped_after_submission")
        self.assertEqual([event[0] for event in self.transport.events], ["warm", "dial", "remove"])
        pilot.set_stop(self.db, False)
        await self.attempt()
        self.assertEqual(len(self.transport.events), 3)

    async def test_recover_unknown_call_before_other_slots(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        self.assertIsNotNone(timed.claim(self.db, self.batch, self.slot, self.approval, self.when))
        second = self.batch["slots"][1]
        second_start = timed.read_time(second["at"])
        self.assertIsNone(timed.claim(self.db, self.batch, second, self.approval, second_start))
        self.transport.fail_to_remove = True
        await timed.recover(self.db, self.transport)
        self.assertEqual(self.status(), "cleanup_pending")
        self.assertIsNone(timed.claim(self.db, self.batch, second, self.approval, second_start))
        self.transport.fail_to_remove = False
        await timed.recover(self.db, self.transport)
        self.assertEqual(self.status(), "interrupted_unknown")
        self.assertIsNone(timed.claim(self.db, self.batch, self.slot, self.approval, self.when))

    async def test_wrong_recipient_or_route_or_over_budget_blocks(self):
        pilot.set_stop(self.db, False)
        changes = (
            ("trunk_id", timed.TRIAL), ("batch_hash", "unapproved"), ("handset_qa_ref", ""),
            ("recipient_evidence", dict.fromkeys(self.approval["recipient_evidence"], {
                "phone": "+911111111111",
            })),
            ("cost", {**self.approval["cost"], "spendable_balance": {"inr_paise": 700, "usd_micros": 849_999}}),
        )
        for field, value in changes:
            invalid = {**self.approval, field: value}
            with self.subTest(field=field), self.assertRaises(ValueError):
                await timed.execute_slot(self.db, self.batch, self.slot, invalid, self.transport, self.clock)
        self.assertEqual(self.transport.events, [])

    def test_daily_reservations_and_immutable_batch(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        changed = deepcopy(self.batch)
        changed["slots"][0]["context"]["relevant_service"] = "different"
        with self.assertRaises(ValueError):
            timed.stage(self.db, changed)
        for slot in self.batch["slots"]:
            record = timed.claim(self.db, self.batch, slot, self.approval, timed.read_time(slot["at"]))
            self.assertIsNotNone(record)
            timed.finish(self.db, record["room"], "disconnected")
        count, inr, usd = self.db.execute(
            "SELECT COUNT(*),SUM(inr_paise),SUM(usd_micros) FROM timed_pilot_slots"
        ).fetchone()
        self.assertEqual((count, inr, usd), (5, 650, 850_000))

    def test_expired_drafts_require_new_future_review(self):
        with self.assertRaisesRegex(ValueError, "fresh future slots"):
            timed.arm(self.db, self.batch, self.approval, self.when)
        timed.arm(self.db, self.batch, self.approval, self.clock())
        self.assertTrue(timed.allowed(self.db, self.slot["phone"]))
        next_day = deepcopy(self.batch)
        next_day["date"] = "2026-11-30"
        for slot in next_day["slots"]:
            when = timed.read_time(slot["at"]) + timedelta(days=1)
            slot["at"] = when.isoformat()
            slot["id"] = timed.digest([next_day["date"], slot["at"], slot["lead_id"], slot["phone"]])[:24]
        timed.stage(self.db, next_day)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM timed_pilot_slots").fetchone()[0], 10)

    def test_replace_disabled_draft_atomically(self):
        revised = timed.load_batch(REVISED)
        invalid = deepcopy(revised)
        invalid["slots"][1]["at"] = invalid["slots"][0]["at"]
        with self.assertRaises(sqlite3.IntegrityError):
            timed.stage(self.db, invalid, self.batch)
        self.assertEqual(self.status(), "draft")
        timed.stage(self.db, revised, self.batch)
        timed.stage(self.db, revised, self.batch)
        rows = self.db.execute(
            "SELECT lead_id,phone,at,status FROM timed_pilot_slots ORDER BY at",
        ).fetchall()
        self.assertEqual(
            [tuple(row) for row in rows],
            [(slot["lead_id"], slot["phone"], slot["at"], "draft") for slot in revised["slots"]],
        )
        self.assertEqual(self.db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0], 1)

    def test_replace_preserves_attempted_rows(self):
        timed.arm(self.db, self.batch, self.approval, self.clock())
        record = timed.claim(self.db, self.batch, self.slot, self.approval, self.when)
        timed.finish(self.db, record["room"], "disconnected")
        pilot.set_stop(self.db, True)
        with self.assertRaises(ValueError):
            timed.stage(self.db, timed.load_batch(REVISED), self.batch)
        self.assertEqual(self.status(), "disconnected")

    def test_process_lock_is_exclusive(self):
        with timed.runner_lock(self.db_path):
            with self.assertRaises(OSError), timed.runner_lock(self.db_path):
                self.fail("The same database cannot have a second worker")
        with timed.runner_lock(self.db_path):
            pass

    async def test_sip_adapter_uses_approved_caller_and_duration(self):
        sip = SimpleNamespace(
            list_sip_outbound_trunk=AsyncMock(return_value=api.ListSIPOutboundTrunkResponse(items=[
                api.SIPOutboundTrunkInfo(
                    sip_trunk_id=self.approval["trunk_id"], address=self.approval["carrier_address"],
                    numbers=[self.approval["caller_id"]],
                ),
            ])),
            create_sip_participant=AsyncMock(return_value=SimpleNamespace(participant_id="mock")),
        )
        transport = timed.LiveKitTransport.__new__(timed.LiveKitTransport)
        transport.api = api
        transport.client = SimpleNamespace(sip=sip)
        await transport.verify_route(self.approval)
        await transport.dial("mock-room", self.slot, self.approval)
        request = sip.create_sip_participant.call_args.args[0]
        self.assertEqual(request.sip_trunk_id, self.approval["trunk_id"])
        self.assertEqual(request.sip_number, self.approval["caller_id"])
        self.assertEqual(request.sip_call_to, self.slot["phone"])
        self.assertEqual(request.max_call_duration.seconds, 120)
        self.assertEqual(request.ringing_timeout.seconds, 25)


if __name__ == "__main__":
    unittest.main()
