"""Local five-call pilot planner. Use the timed subcommand for date-bound dispatch."""

import argparse
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import date, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent
LEADS = ROOT.parent / "leadflow-ai/data/local-business/latest.json"
TIMEZONE = "Asia/Kolkata"
try:
    IST = ZoneInfo(TIMEZONE)
except ZoneInfoNotFoundError:
    # Windows may lack IANA data. The pilot uses modern Indian time (UTC+05:30).
    IST = timezone(timedelta(hours=5, minutes=30), TIMEZONE)
EARLIEST = date(2026, 11, 29)
START, END = time(19), time(21)
DAILY_MAX, MAX_SECONDS = 5, 180
EVIDENCE = (
    "route_ref", "kyc_dlt_ref", "purpose_and_window_ref", "technical_check_ref",
    "balance_check_ref", "owner_batch_approval_ref",
)


def phone_key(value):
    if not isinstance(value, str) or len(value) > 30:
        return None
    digits = re.sub(r"[ ().-]", "", value.strip())
    if re.fullmatch(r"[1-9][0-9]{9}", digits):
        return "+91" + digits
    if re.fullmatch(r"\+?91[1-9][0-9]{9}", digits):
        return "+" + digits.lstrip("+")
    return None


def website(value):
    if not isinstance(value, str) or not value or any(c.isspace() for c in value):
        return False
    try:
        parsed = urlsplit(value)
        return parsed.scheme in {"https", "http"} and bool(parsed.hostname) and not parsed.username
    except ValueError:
        return False


def present(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 1000


def audit_source(path):
    # Source records never supply approval, consent, DNC or approved voice pitches.
    if path.stat().st_size > 20_000_000:
        raise ValueError("Lead snapshot exceeds the 20 MB limit")
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    rows = [row for city in data["cities"] for row in city["rows"]]
    return {
        "records": len(rows),
        "name_present": sum(present(r.get("name")) for r in rows),
        "india_phone_shape": sum(phone_key(r.get("phone")) is not None for r in rows),
        "website_url_shape": sum(website(r.get("website")) for r in rows),
        "category_present": sum(present(r.get("category")) for r in rows),
        "website_observation_present_unreviewed": sum(
            bool((r.get("enrichment") or {}).get("websiteObservation")) for r in rows
        ),
        "verified_voice_consent": 0,
        "verified_dnc_clear": 0,
        "approved_voice_pitch": 0,
        "eligible": 0,
    }


def connect(path):
    db = sqlite3.connect(path, isolation_level="IMMEDIATE")
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS settings(
            id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL
        );
        INSERT OR IGNORE INTO settings VALUES (1, 1);
        CREATE TABLE IF NOT EXISTS queue(
            phone TEXT PRIMARY KEY, day TEXT NOT NULL, context TEXT NOT NULL,
            max_cost_paise INTEGER NOT NULL CHECK(max_cost_paise > 0)
        );
        CREATE TABLE IF NOT EXISTS attempts(
            phone TEXT PRIMARY KEY, day TEXT NOT NULL, at TEXT NOT NULL,
            deadline TEXT NOT NULL, reserve_paise INTEGER NOT NULL, result TEXT
        );
        CREATE UNIQUE INDEX IF NOT EXISTS one_in_flight ON attempts ((1))
            WHERE result IS NULL;
        CREATE TABLE IF NOT EXISTS dnc(phone TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS callbacks(
            session_id TEXT PRIMARY KEY, phone TEXT NOT NULL, assignee TEXT NOT NULL,
            preferred_time TEXT NOT NULL, status TEXT NOT NULL
        );
    """)
    return db


def enqueue(db, row, day, max_cost_paise):
    """Stage reviewed context. Raw lead snapshots cannot be imported here."""
    phone = phone_key(row.get("phone"))
    required = ("business_name", "industry", "observation", "approval_ref", "pitch",
                "consent_ref", "dnc_check_ref")
    if (
        not phone or not website(row.get("website"))
        or not website(row.get("observation_url"))
        or not all(present(row.get(field)) for field in required)
        or row.get("consent_purpose") != "automated_promotional_voice"
        or row.get("dnc_clear") is not True
        or type(max_cost_paise) is not int or max_cost_paise < 1
        or day < EARLIEST
    ):
        raise ValueError("Lead is missing a reviewed pitch, consent, DNC, evidence or cost")
    context = {field: row[field].strip() for field in required}
    context.update(website=row["website"], observation_url=row["observation_url"])
    with db:
        return bool(db.execute(
            "INSERT OR IGNORE INTO queue VALUES (?, ?, ?, ?)",
            (phone, day.isoformat(), json.dumps(context), max_cost_paise),
        ).rowcount)


def set_stop(db, stopped):
    with db:
        db.execute("UPDATE settings SET stopped=? WHERE id=1", (int(stopped),))


def reserve(db, now, approval):
    """Claim at most one mock attempt in a transaction. No live mode exists."""
    if now.utcoffset() is None:
        raise ValueError("An explicit timezone is required")
    now = now.astimezone(IST)
    day = now.date().isoformat()
    deadline = now + timedelta(seconds=MAX_SECONDS)
    ceiling = approval.get("daily_ceiling_paise")
    phones = approval.get("approved_phones")
    if not (
        now.date() >= EARLIEST and START <= now.time() < END
        and deadline.date() == now.date() and deadline.time() <= END
        and approval.get("approved_day") == day
        and all(present(approval.get(key)) for key in EVIDENCE)
        and type(ceiling) is int and ceiling > 0
        and isinstance(phones, list) and 1 <= len(phones) <= DAILY_MAX
        and all(phone_key(phone) == phone and isinstance(phone, str) for phone in phones)
        and len(set(phones)) == len(phones)
    ):
        return None
    db.execute("BEGIN IMMEDIATE")
    with db:
        if db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0]:
            return None
        if db.execute("SELECT 1 FROM attempts WHERE result IS NULL").fetchone():
            return None
        count, reserved = db.execute(
            "SELECT count(*), coalesce(sum(reserve_paise), 0) FROM attempts WHERE day=?",
            (day,),
        ).fetchone()
        if count >= DAILY_MAX:
            return None
        row = db.execute("""
            SELECT * FROM queue WHERE day=? AND max_cost_paise <= ?
            AND phone IN (SELECT value FROM json_each(?))
            AND NOT EXISTS (SELECT 1 FROM attempts WHERE phone=queue.phone)
            AND NOT EXISTS (SELECT 1 FROM dnc WHERE phone=queue.phone)
            ORDER BY rowid LIMIT 1
        """, (day, ceiling - reserved, json.dumps(phones))).fetchone()
        if row is None:
            return None
        db.execute("INSERT INTO attempts VALUES (?, ?, ?, ?, ?, NULL)", (
            row["phone"], day, now.isoformat(), deadline.isoformat(), row["max_cost_paise"],
        ))
        return dict(row) | {"deadline": deadline.isoformat()}


def complete_mock(db, phone, result):
    if result not in {"mock_connected", "mock_no_answer", "mock_failed", "mock_stopped"}:
        raise ValueError("Unknown simulation result")
    with db:
        db.execute(
            "UPDATE attempts SET result=? WHERE phone=? AND result IS NULL",
            (result, phone),
        )


def reconcile_callback(db, session_id, phone, outcome, assignee):
    """Import a trusted, final outcome file after the operator matches its call."""
    phone = phone_key(phone)
    if not isinstance(outcome, dict) or outcome.get("outbound") is not True:
        raise ValueError("An outbound call's final outcome is required")
    if not phone or not present(session_id) or assignee not in {
        "Pushkar Tuse", "Aditya Achuthan"
    }:
        raise ValueError("A matched call and founder assignee are required")
    with db:
        if outcome.get("do_not_call") is True:
            db.execute("INSERT OR IGNORE INTO dnc VALUES (?)", (phone,))
            db.execute("UPDATE callbacks SET status='cancelled' WHERE phone=?", (phone,))
        else:
            callback = outcome.get("callback") or {}
            preference = callback.get("preferred_time_ist")
            if not (
                outcome.get("outcome") == "callback_requested"
                and outcome.get("do_not_call") is False
                and outcome.get("outbound") is True
                and callback.get("consent") is True
                and callback.get("time_preference_confirmed") is True
                and present(preference)
            ):
                return
            # A stale replay must not recreate a cancelled request.
            db.execute("""
                INSERT OR IGNORE INTO callbacks
                SELECT ?, ?, ?, ?, 'requested' WHERE NOT EXISTS
                (SELECT 1 FROM dnc WHERE phone=?)
            """, (session_id, phone, assignee, preference, phone))


def main():
    if sys.argv[1:2] == ["timed"]:
        from pilot_timed import main as timed_main
        timed_main(sys.argv[2:])
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("audit", "status", "stop", "callbacks", "reconcile"))
    parser.add_argument("--session-id")
    parser.add_argument("--phone")
    parser.add_argument("--outcome", type=Path)
    parser.add_argument("--assignee")
    parser.add_argument("--show-phone", action="store_true")
    args = parser.parse_args()
    if args.action == "audit":
        result = audit_source(LEADS)
    else:
        with closing(connect(ROOT / "pilot.local.sqlite3")) as db:
            if args.action == "stop":
                set_stop(db, True)
            if args.action == "reconcile":
                if not args.outcome or args.outcome.stat().st_size > 100_000:
                    parser.error("Supply a trusted final outcome JSON under 100 KB")
                outcome = json.loads(args.outcome.read_text(encoding="utf-8-sig"))
                reconcile_callback(db, args.session_id, args.phone, outcome, args.assignee)
            result = {
                "mode": "dry-run-only", "stopped": bool(
                    db.execute("SELECT stopped FROM settings WHERE id=1").fetchone()[0]
                ),
                "queued": db.execute("SELECT count(*) FROM queue").fetchone()[0],
                "attempts": db.execute("SELECT count(*) FROM attempts").fetchone()[0],
                "daily_max": DAILY_MAX, "max_connected_seconds": MAX_SECONDS,
                "timezone": TIMEZONE, "window": [START.isoformat(), END.isoformat()],
                "daily_ceiling_paise": None, "approval": "required",
            }
            if args.action == "callbacks":
                result["callbacks"] = []
                for row in db.execute("SELECT * FROM callbacks ORDER BY rowid"):
                    item = dict(row)
                    if not args.show_phone:
                        del item["phone"]
                    result["callbacks"].append(item)
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
