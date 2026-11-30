"""Use the existing LiveKit dispatch and Vobiz SIP transport for approved campaigns."""

import asyncio
import json
import re
import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from campaign import (campaign_plan, claim, fingerprint, instant, load, mark_dispatch, now,
                      settle, transaction)


def authorize(approval, scope, plan, when, trial):
    minutes = (plan["max_seconds"] + 59) // 60
    if not (approval.get("enabled") is True and approval.get("fingerprint") == scope
            and approval.get("route_ref") == plan["route"]
            and approval.get("carrier_approval_ref") and approval.get("owner_approval_ref")
            and re.fullmatch(r"ST_[A-Za-z0-9]+", approval.get("trunk_id") or "")
            and re.fullmatch(r"\+91140[0-9]+", approval.get("caller_id") or "")
            and (approval.get("carrier_address") or "").endswith(".sip.vobiz.ai")
            and re.fullmatch(r"p_[A-Za-z0-9]+", plan.get("project_console_id") or "")
            and approval.get("trunk_id") != trial
            and approval["trunk_id"] == plan["trunk_id"]
            and approval["caller_id"] == plan["caller_id"]
            and approval["carrier_address"] == plan["carrier_address"]
            and approval["agent_version"] == plan["agent_version"]
            and instant(approval["approved_at"]) <= when.timestamp()
            and (when + timedelta(seconds=plan["max_seconds"] + 100)).timestamp() <= instant(approval["expires_at"])
            and approval.get("balance_ref")):
        raise ValueError("Campaign, route or current funding approval is missing or expired")
    if plan["reserve_usd"] < 62135 * minutes or plan["reserve_inr"] < 44 * minutes:
        raise ValueError("The per-call reserve must cover the configured call duration")


def legacy_gate(pilot_db):
    with closing(sqlite3.connect(pilot_db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        stopped = db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()
        if stopped is None or stopped[0]:
            raise ValueError("Shared emergency stop is on")
        excluded = {row[0] for row in db.execute("SELECT phone FROM dnc")}
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='timed_pilot_slots'").fetchone():
            rows = db.execute("SELECT phone,lead_id,status,details FROM timed_pilot_slots")
            for phone, lead_id, state, details in rows:
                if state in {"claimed", "cleanup_pending"}:
                    raise ValueError("Unresolved legacy attempt")
                if json.loads(details or "{}").get("dial_requested_at") or state == "disconnected":
                    excluded.add(phone)
                    excluded.add(lead_id)
        if db.execute("SELECT 1 FROM attempts WHERE result IS NULL").fetchone():
            raise ValueError("Unresolved legacy attempt")
        excluded.update(row[0] for row in db.execute("SELECT phone FROM attempts"))
    return excluded


async def dispatch(db, transport, key, prospect, approval, plan, check):
    from pilot_timed import ENGAGEMENT_POLICY

    room = "leadflow-campaign-" + key
    details = {"room": room}
    db.execute("UPDATE attempt SET result=? WHERE id=? AND ended IS NULL", (json.dumps(details), key))
    submitted = False
    result = None
    try:
        room_id = await asyncio.wait_for(transport.warm(room, {
            **prospect["context"], "pilot_duration_policy": ENGAGEMENT_POLICY,
        }), 50)
        if room_id:
            session = f"https://cloud.livekit.io/projects/{plan['project_console_id']}/sessions/{room_id}"
            details.update(room_id=room_id, session_url=session)
        if prospect["phone"] in check():
            raise ValueError("Recipient has been excluded")
        mark_dispatch(db, key, details)
        submitted = True
        details.update(await asyncio.wait_for(transport.dial(
            room, prospect, {**approval, "max_call_seconds": plan["max_seconds"]}), 35))
        db.execute("UPDATE attempt SET result=? WHERE id=? AND ended IS NULL", (json.dumps(details), key))
        result = "answered_unknown"
        try:
            details["end_reason"] = await asyncio.wait_for(
                transport.until_disconnect(room, details), plan["max_seconds"] + 5)
        except Exception as exc:
            details["end_reason"] = type(exc).__name__
    except Exception as exc:
        details["error"] = type(exc).__name__
        if not submitted:
            result = "failed"
        elif getattr(exc, "code", None) == "canceled" and getattr(exc, "message", "") == "sip request timed out":
            result = "unanswered"
        elif str(getattr(exc, "sip_status_code", "")) in {"404", "410", "480", "486", "603"}:
            result = "unavailable"
    try:
        await asyncio.wait_for(transport.remove(room), 10)
    except Exception:
        result = None
    if result is None:
        with transaction(db):
            db.execute("UPDATE attempt SET state='unknown', result=? WHERE id=?",
                       (json.dumps(details), key))
        return False
    if not submitted:
        db.execute("UPDATE attempt SET state='setup_failed' WHERE id=?", (key,))
    settle(db, key, now(), {**details, "outcome": result, "outcome_ref": "LiveKit transport"})
    return True


async def run(db, args):
    from dotenv import load_dotenv
    from pilot_timed import LiveKitTransport, TRIAL, runner_lock, verify_dispatch

    plan = campaign_plan(db, args.id)
    scope = fingerprint(db, args.id)

    def stop_reason(reason):
        db.execute("INSERT OR IGNORE INTO campaign_event VALUES (?,?,?,?)",
                   (now().timestamp(), args.id, "", reason))
        print(reason, flush=True)

    def check():
        authorize(load(args.approval), scope, plan, now(), TRIAL)
        return legacy_gate(args.pilot_db)

    with runner_lock(args.pilot_db):
        check()
        with transaction(db):
            db.execute("UPDATE attempt SET state='unknown' WHERE ended IS NULL")
        load_dotenv(Path(__file__).with_name(".env.local"))
        transport = LiveKitTransport(args.livekit_cli)
        try:
            while True:
                excluded = check()
                approval = load(args.approval)
                authorize(approval, scope, plan, now(), TRIAL)
                checked = instant(approval["balance_checked_at"])
                if not 0 <= now().timestamp() - checked <= 300:
                    stop_reason("balance_snapshot_expired")
                    return
                if db.execute("""SELECT 1 FROM attempt WHERE campaign_id=? AND ended IS NOT NULL
                    AND (actual_usd IS NULL OR actual_inr IS NULL
                         OR json_extract(result,'$.outcome')='answered_unknown')""", (args.id,)).fetchone():
                    await asyncio.sleep(10)
                    continue
                # A provider snapshot is a point in time. Deduct later liabilities conservatively.
                funds = dict(approval["funds"])
                with closing(db.execute("""SELECT COALESCE(SUM(COALESCE(actual_usd,reserved_usd)),0),
                    COALESCE(SUM(COALESCE(actual_inr,reserved_inr)),0) FROM attempt WHERE started >= ?
                    OR actual_usd IS NULL OR actual_inr IS NULL""",
                                        (checked,))) as rows:
                    deductions = rows.fetchone()
                for index, key in enumerate(("usd", "inr")):
                    funds[key] -= deductions[index]
                await verify_dispatch(transport, approval)
                job, reason = claim(db, args.id, now(), funds, excluded)
                if reason == "cooldown":
                    await asyncio.sleep(15)
                    continue
                if job is None:
                    stop_reason(reason)
                    return
                key, prospect = job
                if not await dispatch(db, transport, key, prospect, approval, plan, check):
                    stop_reason("unresolved_call")
                    return
        finally:
            await transport.client.aclose()
