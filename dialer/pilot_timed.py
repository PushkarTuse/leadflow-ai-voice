"""Date-bound promotional pilot. Staging and status never call the network."""

import argparse
import asyncio
import hashlib
import json
import logging
import math
import os
import re
import shutil
from contextlib import closing, contextmanager, suppress
from datetime import datetime, time, timedelta
from pathlib import Path

import pilot


AGENT = "leadflow-test-india"
AGENT_ID = "CA_EouNkkBLXYfp"
VERSION = "MkNeew43Tz6G"
TRIAL = "ST_2u3yernDbxED"
START, END = time(18), time(21)
WARM = timedelta(seconds=45)
START_TOLERANCE = timedelta(seconds=1)
RING_SECONDS = 25
LEGACY_CALL_SECONDS = 120
ROUTE_CHECKS = (
    "route_ref", "kyc_dlt_ref", "purpose_and_window_ref", "handset_qa_ref",
    "balance_check_ref", "cost_upper_bound_ref", "owner_batch_approval_ref",
)
ROOT = Path(__file__).resolve().parent
TRIAL_EXCEPTION_DATE = "2026-11-29"
TRIAL_EXCEPTION_CALLER_ID = "+918064264631"
TRIAL_EXCEPTION_ADDRESS = "dc9e30e5.sip.vobiz.ai"
TRIAL_EXCEPTION_BATCH = "pilot-2026-11-29-revised.draft.json"
TRIAL_EXCEPTION_ATTESTATION = "pilot-2026-11-29-owner-attestation.json"
TRIAL_EXCEPTION_HASH = ""  # Restore a locally reviewed batch hash before enabling dialling.
ENGAGEMENT_DATE = "2026-11-30"
ENGAGEMENT_POLICY = "engagement_with_silence_watchdog"
ENGAGEMENT_BATCH = "pilot-2026-11-30.draft.json"
ENGAGEMENT_ATTESTATION = "pilot-2026-11-30-owner-attestation.json"
ENGAGEMENT_HASH = ""  # Restore a locally reviewed batch hash before enabling dialling.
POST_CALL_COOLDOWN = timedelta(minutes=3)
AGENT_HEARTBEAT_TIMEOUT = 45
# Historical blended usage plus 15% reserve, measured in microdollars per minute.
INFERENCE_RESERVE_PER_MINUTE = 62135
VOBIZ_RESERVE_PER_MINUTE = 44
MIN_RESERVE_MINUTES = 5
logger = logging.getLogger(__name__)


def now_ist():
    return datetime.now(pilot.IST)


def read_time(value):
    value = datetime.fromisoformat(value)
    if value.utcoffset() is None:
        raise ValueError("Timestamp must specify an offset")
    return value.astimezone(pilot.IST)


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(encode(value).encode("utf-8")).hexdigest()


def engagement_mode(batch):
    return batch["date"] == ENGAGEMENT_DATE and batch.get("duration_policy") == ENGAGEMENT_POLICY


def runtime_version(batch):
    if not engagement_mode(batch):
        return VERSION
    attestation = json.loads((ROOT / ENGAGEMENT_ATTESTATION).read_text(encoding="utf-8"))
    if (attestation.get("batch_sha256") != ENGAGEMENT_HASH or digest(batch) != ENGAGEMENT_HASH
            or not attestation.get("deployed_agent_version")):
        raise ValueError("The engagement release has not been verified for this batch")
    return attestation["deployed_agent_version"]


def load_batch(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    slots = data["slots"]
    if not 1 <= len(slots) <= 5 or data["agent_version"] != VERSION:
        raise ValueError("Expected one to five slots for the approved release")
    date = data["date"]
    first_allowed = time(13) if engagement_mode(data) else START
    connected_limit = 0 if engagement_mode(data) else LEGACY_CALL_SECONDS
    leads, phones = set(), set()
    previous = None
    for slot in slots:
        when = read_time(slot["at"])
        latest_finish = when + timedelta(seconds=RING_SECONDS + connected_limit) + START_TOLERANCE
        if (when.date().isoformat() != date or not first_allowed <= when.time() < END
                or latest_finish.time() >= END or when.second or when.microsecond
                or previous is not None and when - previous < timedelta(minutes=10)):
            raise ValueError("Slots must be at least ten minutes apart and finish within the approved window")
        phone = slot["phone"]
        if not re.fullmatch(r"\+91[1-9][0-9]{9}", phone) or phone in phones or slot["lead_id"] in leads:
            raise ValueError("Require distinct leads and normalized Indian destinations")
        context_path = (ROOT / slot["context_file"]).resolve()
        if not context_path.is_relative_to(ROOT / "draft-context"):
            raise ValueError("Context must be in the draft-context directory")
        context = json.loads(context_path.read_text(encoding="utf-8"))
        if str(context["lead_id"]) != slot["lead_id"] or context["business_name"] != slot["business"]:
            raise ValueError("Context identity differs from slot identity")
        slot["context"] = context
        slot["id"] = digest([date, when.isoformat(), slot["lead_id"], phone])[:24]
        slot["at"] = when.isoformat()
        leads.add(slot["lead_id"])
        phones.add(phone)
        previous = when
    return data


def connect(path):
    db = pilot.connect(path)
    schema = """
        CREATE TABLE IF NOT EXISTS timed_pilot_slots (
            id TEXT PRIMARY KEY,
            day TEXT NOT NULL,
            at TEXT NOT NULL UNIQUE,
            lead_id TEXT NOT NULL,
            phone TEXT NOT NULL,
            room TEXT NOT NULL UNIQUE,
            batch_hash TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            inr_paise INTEGER NOT NULL DEFAULT 0,
            usd_micros INTEGER NOT NULL DEFAULT 0,
            details TEXT,
            UNIQUE(day, lead_id),
            UNIQUE(day, phone)
        )
    """
    with db:
        db.execute("BEGIN IMMEDIATE")
        prior = db.execute("SELECT sql FROM sqlite_master WHERE name='timed_pilot_slots'").fetchone()
        migrate = prior is not None and "phone TEXT NOT NULL UNIQUE" in prior["sql"]
        if migrate:
            db.execute("ALTER TABLE timed_pilot_slots RENAME TO previous_timed_pilot_slots")
        db.execute(schema)
        if migrate:
            db.execute("INSERT INTO timed_pilot_slots SELECT * FROM previous_timed_pilot_slots")
            db.execute("DROP TABLE previous_timed_pilot_slots")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS timed_pilot_in_flight
                      ON timed_pilot_slots ((1)) WHERE status IN ('claimed', 'cleanup_pending')""")
        db.execute("""CREATE TABLE IF NOT EXISTS timed_pilot_armed (
                      id INTEGER PRIMARY KEY CHECK(id=1), batch_hash TEXT NOT NULL)""")
    return db


def stage(db, batch, previous_batch=None):
    batch_hash = digest(batch)
    with db:
        db.execute("BEGIN IMMEDIATE")
        if previous_batch is not None:
            previous_hash = digest(previous_batch)
            if previous_hash == batch_hash or previous_batch["date"] != batch["date"]:
                raise ValueError("Replacement must be a different batch for the same date")
            current = db.execute(
                "SELECT status, inr_paise, usd_micros, details FROM timed_pilot_slots WHERE batch_hash=?",
                (previous_hash,),
            ).fetchall()
            if not db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0] or db.execute(
                "SELECT 1 FROM timed_pilot_armed WHERE batch_hash IN (?,?)", (previous_hash, batch_hash),
            ).fetchone():
                raise ValueError("Only unarmed drafts may be replaced while the emergency stop is on")
            if current:
                if len(current) != len(previous_batch["slots"]) or any(
                    tuple(row) != ("draft", 0, 0, None) for row in current
                ):
                    raise ValueError("Replacement would remove attempted or incomplete schedule history")
                db.execute("DELETE FROM timed_pilot_slots WHERE batch_hash=?", (previous_hash,))
            else:
                existing = db.execute(
                    "SELECT COUNT(*) FROM timed_pilot_slots WHERE batch_hash=?", (batch_hash,),
                ).fetchone()[0]
                if existing != len(batch["slots"]):
                    raise ValueError("Previous draft batch is missing")
        for slot in batch["slots"]:
            db.execute(
                """INSERT INTO timed_pilot_slots (id,day,at,lead_id,phone,room,batch_hash)
                   VALUES (?,?,?,?,?,?,?) ON CONFLICT(id) DO NOTHING""",
                (slot["id"], batch["date"], slot["at"], slot["lead_id"], slot["phone"],
                 "leadflow-pilot-" + slot["id"], batch_hash),
            )
            existing = db.execute("SELECT batch_hash FROM timed_pilot_slots WHERE id=?", (slot["id"],)).fetchone()
            if existing["batch_hash"] != batch_hash:
                raise ValueError("Staged batch changed; owner must review and stage a new dated batch")


def owner_reported_trial_exception(batch, approval, now):
    """Bind the reported carrier exception to this trunk, date and reviewed slots."""
    if engagement_mode(batch):
        if (now.astimezone(pilot.IST).date().isoformat() != ENGAGEMENT_DATE
                or approval["trunk_id"] != TRIAL or approval["caller_id"] != TRIAL_EXCEPTION_CALLER_ID
                or approval["carrier_address"] != TRIAL_EXCEPTION_ADDRESS
                or approval["route_ref"] != "owner-reported:" + ENGAGEMENT_ATTESTATION):
            return False
        try:
            record = json.loads((ROOT / ENGAGEMENT_ATTESTATION).read_text(encoding="utf-8"))
            reviewed = load_batch(ROOT / ENGAGEMENT_BATCH)
            return (
                record["record_type"] == "owner_attestation"
                and record["batch_file"] == ENGAGEMENT_BATCH
                and record["agent_version"] == VERSION
                and record["date"] == ENGAGEMENT_DATE
                and record["batch_sha256"] == ENGAGEMENT_HASH == digest(reviewed) == digest(batch)
                and record["trunk_id"] == TRIAL
                and record["caller_id"] == TRIAL_EXCEPTION_CALLER_ID
                and record["authorization"] == "owner_reported"
                and record["recipient_permissions_attested"] is True
                and record["duration_policy"] == ENGAGEMENT_POLICY
                and record["max_calls"] == len(batch["slots"]) == 5
                and record["concurrency"] == 1 and record["automatic_retries"] is False
            )
        except (OSError, KeyError, TypeError, ValueError):
            return False
    if (batch["date"] != TRIAL_EXCEPTION_DATE or now.astimezone(pilot.IST).date().isoformat() != TRIAL_EXCEPTION_DATE
            or approval["trunk_id"] != TRIAL or approval["caller_id"] != TRIAL_EXCEPTION_CALLER_ID
            or approval["carrier_address"] != TRIAL_EXCEPTION_ADDRESS
            or approval["route_ref"] != "owner-reported:" + TRIAL_EXCEPTION_ATTESTATION):
        return False
    try:
        record = json.loads((ROOT / TRIAL_EXCEPTION_ATTESTATION).read_text(encoding="utf-8"))
        carrier = record["owner_reported_carrier_authorization"]
        reviewed = load_batch(ROOT / TRIAL_EXCEPTION_BATCH)
        if (record["record_type"] != "owner_attestation" or record["agent_version"] != VERSION
                or record["batch_file"] != TRIAL_EXCEPTION_BATCH
                or record["batch_sha256"] != TRIAL_EXCEPTION_HASH or digest(reviewed) != TRIAL_EXCEPTION_HASH
                or record["owner_confirmations"]["authorizes_this_exact_batch"] is not True
                or carrier["provider"] != "Vobiz" or carrier["caller_id"] != TRIAL_EXCEPTION_CALLER_ID
                or carrier["recorded_on_ist"] != TRIAL_EXCEPTION_DATE
                or carrier["max_connected_seconds"] != LEGACY_CALL_SECONDS
                or carrier["max_calls"] != len(reviewed["slots"]) or carrier["concurrency"] != 1
                or carrier["automatic_retries"] is not False):
            return False
    except (OSError, KeyError, TypeError, ValueError):
        return False

    # load_batch validates new times. Slot times and derived IDs are the only
    # changes this exception permits to the reviewed recipients and contexts.
    def without_timing(slots):
        return [{key: value for key, value in slot.items() if key not in {"at", "id"}} for slot in slots]

    return without_timing(batch["slots"]) == without_timing(reviewed["slots"])


def validate_approval(batch, approval, now):
    if approval.get("batch_hash") != digest(batch) or approval.get("agent_version") != runtime_version(batch):
        raise ValueError("Approval must identify the exact staged batch and release")
    owner_pilot = engagement_mode(batch) and approval.get("trunk_id") == TRIAL
    checks = ("route_ref", "balance_check_ref", "owner_batch_approval_ref") if owner_pilot else ROUTE_CHECKS
    if any(not isinstance(approval.get(key), str) or not approval[key].strip() for key in checks):
        raise ValueError("Provider, QA, balance, cost ceiling and owner approval references are required")
    if approval["trunk_id"] == TRIAL:
        if not owner_reported_trial_exception(batch, approval, now):
            raise ValueError("The trial trunk requires the date-bound owner-reported carrier exception")
    elif (not re.fullmatch(r"ST_[A-Za-z0-9]+", approval["trunk_id"])
            or not re.fullmatch(r"\+91140[0-9]+", approval["caller_id"])
            or not approval["carrier_address"].endswith(".sip.vobiz.ai")):
        raise ValueError("An approved Vobiz promotional trunk and caller ID are required")
    checked = read_time(approval["balances_checked_at"])
    until = read_time(approval["approval_expires_at"])
    if not checked <= now <= until:
        raise ValueError("The balance snapshot must cover the execution time")
    if owner_pilot:
        if (approval["owner_batch_approval_ref"] != approval["route_ref"]
                or checked.date().isoformat() != ENGAGEMENT_DATE or until.date() != checked.date()
                or until.time() > END):
            raise ValueError("The owner attestation and balance snapshot are only valid for this pilot date")
    elif until - checked > timedelta(hours=1):
        raise ValueError("Approved balances must be checked within one hour")
    cost = approval["cost"]
    admission_floor = {
        "inr_paise": MIN_RESERVE_MINUTES * VOBIZ_RESERVE_PER_MINUTE,
        "usd_micros": MIN_RESERVE_MINUTES * INFERENCE_RESERVE_PER_MINUTE,
    }
    for unit in ("inr_paise", "usd_micros"):
        maximum = cost["max_per_attempt"][unit]
        cap = cost["batch_cap"][unit]
        cleared = cost["spendable_balance"][unit]
        if any(type(value) is not int for value in (maximum, cap, cleared)):
            raise ValueError("Budget amounts must be whole minor units")
        if engagement_mode(batch) and maximum < admission_floor[unit]:
            raise ValueError("Remaining credit must cover the five-minute call reserve")
        reservation = maximum if engagement_mode(batch) else maximum * len(batch["slots"])
        if not 0 < reservation <= cap <= cleared:
            raise ValueError("Required call reserve must fit each independent provider balance")
    if owner_pilot:
        return
    for slot in batch["slots"]:
        evidence = approval["recipient_evidence"][slot["lead_id"]]
        if (evidence["phone"] != slot["phone"] or evidence["scope"] != "automated promotional voice"
                or any(not isinstance(evidence.get(key), str) or not evidence[key].strip()
                       for key in ("agreed_at", "method", "evidence_ref", "recipient_identity_ref",
                                   "dnd_check_ref", "pitch_approval_ref"))
                or read_time(evidence["agreed_at"]) > now):
            raise ValueError("Recipient consent, identity, DND and pitch need exact, reviewable references")


def allowed(db, phone):
    return not db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0] and not db.execute(
        "SELECT 1 FROM dnc WHERE phone=?", (phone,)
    ).fetchone()


def arm(db, batch, approval, now):
    validate_approval(batch, approval, now)
    if any(read_time(slot["at"]) <= now for slot in batch["slots"]):
        raise ValueError("Stage fresh future slots before arming")
    with db:
        db.execute("BEGIN IMMEDIATE")
        staged = db.execute(
            "SELECT COUNT(*) FROM timed_pilot_slots WHERE batch_hash=? AND status='draft'",
            (approval["batch_hash"],),
        ).fetchone()[0]
        if staged != len(batch["slots"]) or any(
            db.execute("SELECT 1 FROM dnc WHERE phone=?", (slot["phone"],)).fetchone()
            for slot in batch["slots"]
        ):
            raise ValueError("Review every slot and clear the batch against do-not-call records")
        db.execute(
            """INSERT INTO timed_pilot_armed VALUES (1,?)
               ON CONFLICT(id) DO UPDATE SET batch_hash=excluded.batch_hash""",
            (approval["batch_hash"],),
        )
        if engagement_mode(batch):
            db.execute("UPDATE timed_pilot_slots SET status='scheduled' WHERE batch_hash=? AND status='draft'",
                       (approval["batch_hash"],))
        db.execute("UPDATE settings SET stopped=0 WHERE id=1")


def budget_used(db, day):
    return db.execute(
        """SELECT COUNT(*), COALESCE(SUM(inr_paise),0), COALESCE(SUM(usd_micros),0)
           FROM timed_pilot_slots WHERE day=? AND inr_paise>0""", (day,),
    ).fetchone()


def can_reserve(usage, approval):
    cost, cap = approval["cost"]["max_per_attempt"], approval["cost"]["batch_cap"]
    return (usage[0] < 5 and usage[1] + cost["inr_paise"] <= cap["inr_paise"]
            and usage[2] + cost["usd_micros"] <= cap["usd_micros"])


def claim(db, batch, slot, approval, now, deferred_until=None):
    validate_approval(batch, approval, now)
    when = read_time(slot["at"])
    deadline = deferred_until or when + START_TOLERANCE
    if not when - WARM <= now < deadline:
        return None
    cost = approval["cost"]["max_per_attempt"]
    with db:
        db.execute("BEGIN IMMEDIATE")
        armed = db.execute("SELECT batch_hash FROM timed_pilot_armed WHERE id=1").fetchone()
        if armed is None or armed["batch_hash"] != approval["batch_hash"] or not allowed(
            db, slot["phone"]
        ) or db.execute(
            "SELECT 1 FROM timed_pilot_slots WHERE status IN ('claimed','cleanup_pending')"
        ).fetchone():
            return None
        if not can_reserve(budget_used(db, batch["date"]), approval):
            return None
        return db.execute(
            """UPDATE timed_pilot_slots SET status='claimed',inr_paise=?,usd_micros=?
               WHERE id=? AND status=? AND batch_hash=? RETURNING room""",
            (cost["inr_paise"], cost["usd_micros"], slot["id"],
             "scheduled" if engagement_mode(batch) else "draft", approval["batch_hash"]),
        ).fetchone()


def finish(db, room, status, details=None):
    with db:
        db.execute(
            "UPDATE timed_pilot_slots SET status=?, details=? WHERE room=?",
            (status, encode(details or {}), room),
        )


async def cleanup(db, transport, room, result, details=None):
    try:
        await asyncio.wait_for(transport.remove(room), 8)
    except Exception as error:
        finish(db, room, "cleanup_pending", {**(details or {}), "cleanup_error": type(error).__name__})
    else:
        finish(db, room, result, details)


async def recover(db, transport):
    rows = db.execute(
        "SELECT room, details FROM timed_pilot_slots WHERE status IN ('claimed','cleanup_pending')"
    ).fetchall()
    for row in rows:
        await cleanup(db, transport, row["room"], "interrupted_unknown", json.loads(row["details"] or "{}"))


async def cancelable(operation, go, timeout):
    task = asyncio.create_task(operation)
    try:
        async with asyncio.timeout(timeout):
            while not task.done():
                if not go():
                    raise InterruptedError("Pilot stopped or destination suppressed")
                await asyncio.wait({task}, timeout=0.2)
            return task.result()
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task


async def execute_slot(db, batch, slot, approval, transport, clock=now_ist, sleep=asyncio.sleep,
                       deferred_until=None, target=None):
    reservation = claim(db, batch, slot, approval, clock(), deferred_until)
    if reservation is None:
        return
    room = reservation["room"]
    when = target or read_time(slot["at"])
    deadline = deferred_until or when + START_TOLERANCE
    engagement = engagement_mode(batch)
    result, details = "setup_failed", {}
    dial_submitted = False

    def go():
        return allowed(db, slot["phone"])

    try:
        if go():
            timeout = max(0.01, min(WARM.total_seconds(), (deadline - clock()).total_seconds()))
            context = slot["context"]
            if engagement:
                context = {**context, "pilot_duration_policy": ENGAGEMENT_POLICY}
            await cancelable(transport.warm(room, context), go, timeout)
        while go() and clock() < when:
            await sleep(min(0.2, (when - clock()).total_seconds()))
        validate_approval(batch, approval, clock())
        if not go():
            result = "stopped_before_dial"
        elif not when <= clock() < deadline:
            result = "missed_start"
        else:
            dial_submitted = True
            details["dial_requested_at"] = clock().isoformat()
            finish(db, room, "claimed", details)
            logger.info("Dial submitted for lead %s at %s", slot["lead_id"], details["dial_requested_at"])
            dial_slot = {**slot, "engagement": True} if engagement else slot
            details.update(await cancelable(transport.dial(room, dial_slot, approval), go, RING_SECONDS + 5))
            finish(db, room, "claimed", details)
            if engagement:
                result = await cancelable(transport.until_disconnect(room, details), go, None)
            else:
                result = await cancelable(transport.until_disconnect(room), go, LEGACY_CALL_SECONDS)
    except InterruptedError:
        result = "stopped_after_submission" if dial_submitted else "stopped_before_dial"
    except TimeoutError:
        result = "cutoff_or_unanswered" if dial_submitted else "missed_start"
    except Exception as error:
        result = "submission_unknown" if dial_submitted else "setup_failed"
        details["error_type"] = type(error).__name__
        if dial_submitted and getattr(error, "code", None):
            result = "sip_error"
            details["provider_code"] = error.code
            details["provider_message"] = str(getattr(error, "message", ""))[:500]
            details["sip_status_code"] = getattr(error, "sip_status_code", None)
            details["sip_status"] = getattr(error, "sip_status", None)
    finally:
        ended = clock()
        details["ended_at"] = ended.isoformat()
        if engagement and details.get("answered_at"):
            seconds = max(0, (ended - read_time(details["answered_at"])).total_seconds())
            details["connected_seconds"] = math.ceil(seconds)
            with db:
                db.execute(
                    """UPDATE timed_pilot_slots SET inr_paise=MAX(inr_paise,?),
                       usd_micros=MAX(usd_micros,?) WHERE room=?""",
                    (math.ceil(seconds / 60) * VOBIZ_RESERVE_PER_MINUTE,
                     math.ceil(seconds / 60 * INFERENCE_RESERVE_PER_MINUTE), room),
                )
        await cleanup(db, transport, room, result, details)
        logger.info("Lead %s outcome %s: %s", slot["lead_id"], result, encode(details))
    if engagement and dial_submitted:
        if (details.get("provider_code") in {"permission_denied", "unauthenticated", "resource_exhausted"}
                or details.get("sip_status_code") in {401, 402, 403, 429}):
            pilot.set_stop(db, True)
        return clock()
    if result == "disconnected" and details.get("answered_at"):
        return read_time(details["answered_at"]), read_time(details["ended_at"])


class LiveKitTransport:
    def __init__(self, cli):
        from aiohttp import ClientTimeout
        from livekit import api
        self.api = api
        self.cli = cli
        self.client = api.LiveKitAPI(timeout=ClientTimeout(total=35))

    async def verify_release(self, expected_version=VERSION):
        command = await asyncio.create_subprocess_exec(
            self.cli, "agent", "status", "--id", AGENT_ID, "--json",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            env={**os.environ, "LK_NO_SKILLS_PROMPT": "1"},
        )
        try:
            output, _ = await command.communicate()
        finally:
            if command.returncode is None:
                with suppress(ProcessLookupError):
                    command.kill()
                await command.wait()
        if command.returncode or not approved_release(json.loads(output), expected_version):
            raise ValueError("Approved Mumbai agent release is unavailable")

    async def verify_route(self, approval):
        api = self.api
        trunks = await self.client.sip.list_sip_outbound_trunk(
            api.ListSIPOutboundTrunkRequest(trunk_ids=[approval["trunk_id"]])
        )
        if len(trunks.items) != 1:
            raise ValueError("Approved outbound trunk was not found")
        trunk = trunks.items[0]
        numbers = {n.removeprefix("+") for n in trunk.numbers}
        if (trunk.sip_trunk_id != approval["trunk_id"] or trunk.address != approval["carrier_address"]
                or numbers != {approval["caller_id"].removeprefix("+")}):
            raise ValueError("Live trunk or caller ID differs from the approved route")

    async def warm(self, room, context):
        api = self.api
        needs_heartbeat = context.get("pilot_duration_policy") == ENGAGEMENT_POLICY
        created = await self.client.room.create_room(api.CreateRoomRequest(
            name=room, empty_timeout=50, departure_timeout=5,
        ))
        await self.client.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(
            room=room, agent_name=AGENT, metadata=encode({**context, "outbound": True}),
        ))
        while True:
            participants = await self.client.room.list_participants(api.ListParticipantsRequest(room=room))
            if any(
                p.kind == api.ParticipantInfo.AGENT
                and (not needs_heartbeat or p.attributes.get("leadflow.heartbeat"))
                for p in participants.participants
            ):
                return created.sid
            await asyncio.sleep(0.2)

    async def dial(self, room, slot, approval):
        api = self.api
        seconds = approval.get("max_call_seconds")
        if seconds is None and not slot.get("engagement"):
            seconds = LEGACY_CALL_SECONDS
        limit = {"max_call_duration": timedelta(seconds=seconds)} if seconds is not None else {}
        response = await self.client.sip.create_sip_participant(api.CreateSIPParticipantRequest(
            sip_trunk_id=approval["trunk_id"], sip_number=approval["caller_id"],
            sip_call_to=slot["phone"], room_name=room, participant_identity="authorized_test_phone",
            wait_until_answered=True,
            ringing_timeout=timedelta(seconds=RING_SECONDS),
            **limit,
        ))
        return {"participant_id": response.participant_id, "answered_at": now_ist().isoformat(),
                "sip_call_id": getattr(response, "sip_call_id", "")}

    async def until_disconnect(self, room, details=None):
        heartbeat, last_update = None, asyncio.get_running_loop().time()
        while True:
            try:
                participants = await self.client.room.list_participants(self.api.ListParticipantsRequest(room=room))
            except self.api.TwirpError as error:
                if error.code == "not_found":
                    return "disconnected"
                raise
            if not any(p.identity == "authorized_test_phone" for p in participants.participants):
                return "disconnected"
            if details is not None:
                agent = next((p for p in participants.participants if p.kind == self.api.ParticipantInfo.AGENT), None)
                now = asyncio.get_running_loop().time()
                if agent is not None:
                    details["session_id"] = agent.attributes.get("leadflow.session_id", "")
                    latest = agent.attributes.get("leadflow.heartbeat")
                    if latest != heartbeat:
                        heartbeat, last_update = latest, now
                if now - last_update >= AGENT_HEARTBEAT_TIMEOUT:
                    return "agent_heartbeat_lost"
            await asyncio.sleep(0.5)

    async def remove(self, room):
        try:
            await self.client.room.delete_room(self.api.DeleteRoomRequest(room=room))
        except self.api.TwirpError as error:
            if error.code != "not_found":
                raise


def approved_release(status, expected_version=VERSION):
    return any(
        row["agentId"] == AGENT_ID and row["agentName"] == AGENT and row["version"] == expected_version
        and any(
            deployment["version"] == expected_version and deployment["region"] == "ap-south"
            and deployment["deploymentEnabled"]
            for deployment in row["agentDeployments"]
        )
        for row in status["agents"]
    )


@contextmanager
def runner_lock(db_path):
    """A process exit releases the lock before the next worker reconciles rooms."""
    with open(str(db_path) + ".lock", "a+b") as lock:
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def record_skip(db, slot, reason, details=None):
    payload = {"at": now_ist().isoformat(), **(details or {})}
    with db:
        db.execute("UPDATE timed_pilot_slots SET status=?, details=? WHERE id=? AND status='scheduled'",
                   (reason, encode(payload), slot["id"]))
    logger.info("Lead %s %s: %s", slot["lead_id"], reason, encode(payload))


async def verify_dispatch(transport, approval):
    async with asyncio.timeout(10):
        async with asyncio.TaskGroup() as checks:
            checks.create_task(transport.verify_release(approval["agent_version"]))
            checks.create_task(transport.verify_route(approval))


async def verify_activation(batch, approval, cli):
    from dotenv import load_dotenv

    validate_approval(batch, approval, now_ist())
    load_dotenv(ROOT / ".env.local")
    transport = LiveKitTransport(cli)
    try:
        await verify_dispatch(transport, approval)
    finally:
        await transport.client.aclose()


async def run(db, batch, approval_path, cli):
    armed = db.execute("SELECT batch_hash FROM timed_pilot_armed WHERE id=1").fetchone()
    if (db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0]
            or armed is None or armed["batch_hash"] != digest(batch)):
        raise ValueError("The emergency stop is on or the exact batch is not armed")
    if not Path(approval_path).is_file():
        raise ValueError("The exact-batch activation approval is missing")
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env.local")
    transport = LiveKitTransport(cli)
    engagement = engagement_mode(batch)
    last_attempt_end = None
    try:
        logger.info("Timed worker started for batch %s", digest(batch))
        await recover(db, transport)
        for index, slot in enumerate(batch["slots"]):
            when = read_time(slot["at"])
            approval = json.loads(Path(approval_path).read_text(encoding="utf-8"))
            deadline = when + START_TOLERANCE
            if engagement:
                if db.execute("SELECT 1 FROM timed_pilot_slots WHERE status='cleanup_pending'").fetchone():
                    for remaining in batch["slots"][index:]:
                        record_skip(db, remaining, "skipped_uncertain_previous_call")
                    break
                if not allowed(db, slot["phone"]):
                    record_skip(db, slot, "skipped_stop_or_dnc")
                    continue
                deadline = datetime.combine(when.date(), END, tzinfo=pilot.IST) - timedelta(seconds=RING_SECONDS)
                if last_attempt_end is not None:
                    when = max(when, last_attempt_end + POST_CALL_COOLDOWN)
                if max(when, now_ist()) >= deadline:
                    record_skip(db, slot, "skipped_outside_window")
                    continue
                validate_approval(batch, approval, now_ist())
                usage = budget_used(db, batch["date"])
                if not can_reserve(usage, approval):
                    available = approval["cost"]["batch_cap"]
                    remainder = {"remaining_inr_paise": max(0, available["inr_paise"] - usage[1]),
                                 "remaining_usd_micros": max(0, available["usd_micros"] - usage[2])}
                    for remaining in batch["slots"][index:]:
                        record_skip(db, remaining, "skipped_budget", remainder)
                    break
                if when > read_time(slot["at"]):
                    logger.info("Lead %s deferred until %s after post-call cooldown", slot["lead_id"], when.isoformat())
            while now_ist() < when - WARM:
                if not allowed(db, slot["phone"]):
                    break
                await asyncio.sleep(max(0, min(0.5, (when - WARM - now_ist()).total_seconds())))
            if not allowed(db, slot["phone"]):
                if engagement:
                    record_skip(db, slot, "skipped_stop_or_dnc")
                continue
            if now_ist() >= deadline:
                if engagement:
                    record_skip(db, slot, "skipped_outside_window")
                continue
            approval = json.loads(Path(approval_path).read_text(encoding="utf-8"))
            validate_approval(batch, approval, now_ist())
            await verify_dispatch(transport, approval)
            ended = await execute_slot(db, batch, slot, approval, transport, deferred_until=deadline, target=when)
            if engagement and ended is not None:
                last_attempt_end = ended
    except Exception as error:
        if engagement:
            for slot in batch["slots"]:
                record_skip(db, slot, "worker_failed", {"error_type": type(error).__name__})
            pilot.set_stop(db, True)
        raise
    finally:
        await transport.client.aclose()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("stage", "status", "stop", "arm", "run"))
    parser.add_argument("--batch", type=Path)
    parser.add_argument("--replace-batch", type=Path)
    parser.add_argument("--db", type=Path, default=ROOT / "pilot.local.sqlite3")
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--livekit-cli", default=shutil.which("lk"))
    args = parser.parse_args(argv)
    if args.replace_batch and args.action != "stage":
        parser.error("--replace-batch is only for staging a revised draft")
    with closing(connect(args.db)) as db:
        if args.action == "stop":
            pilot.set_stop(db, True)
        elif args.action == "status":
            stopped = bool(db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0])
            print("Emergency stop:", "ON" if stopped else "OFF")
            for row in db.execute("SELECT at,lead_id,status FROM timed_pilot_slots ORDER BY at"):
                status = row["status"]
                if status == "draft" and now_ist() >= read_time(row["at"]) + START_TOLERANCE:
                    status = "expired_draft"
                print(row["at"], row["lead_id"], status)
        else:
            if not args.batch or args.action in {"arm", "run"} and not args.approval:
                parser.error("Specify a batch and provide an approval file for arm or run")
            batch = load_batch(args.batch)
            if args.action == "stage":
                previous = None
                if args.replace_batch:
                    if batch.get("supersedes") != args.replace_batch.name:
                        parser.error("The revised draft must identify the batch it supersedes")
                    previous = load_batch(args.replace_batch)
                with runner_lock(args.db):
                    stage(db, batch, previous)
                print("Draft batch hash:", digest(batch))
            elif args.action == "arm":
                approval = json.loads(args.approval.read_text(encoding="utf-8"))
                with runner_lock(args.db):
                    if engagement_mode(batch):
                        if not args.livekit_cli:
                            parser.error("Supply --livekit-cli to verify the configured route and release before arming")
                        asyncio.run(verify_activation(batch, approval, args.livekit_cli))
                    arm(db, batch, approval, now_ist())
                print("Batch armed. Start the live worker separately.")
            else:
                if not args.livekit_cli:
                    parser.error("Supply --livekit-cli to verify the deployed agent release")
                if engagement_mode(batch):
                    logging.basicConfig(filename=ROOT / "pilot-2026-11-30-worker.log",
                                        encoding="utf-8", level=logging.INFO,
                                        format="%(asctime)s %(levelname)s %(message)s")
                with runner_lock(args.db):
                    try:
                        asyncio.run(run(db, batch, args.approval, args.livekit_cli))
                    except Exception:
                        logger.exception("Timed worker stopped before completing the batch")
                        raise


if __name__ == "__main__":
    main()
