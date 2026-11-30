"""Priority-based campaign ledger. Live operation requires separate, scoped approval."""

import argparse
import csv
import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SCOPE = "automated promotional voice"
OUTCOMES = {"unanswered", "unavailable", "failed", "answered_unknown", "automated", "human"}


def json_text(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def now():
    return datetime.now(IST)


def instant(value):
    parsed = datetime.fromisoformat(value)
    if parsed.utcoffset() is None:
        raise ValueError("Timestamps require an offset")
    return parsed.timestamp()


def valid_phone(phone):
    return bool(re.fullmatch(r"\+91[1-9][0-9]{9}", phone or ""))


def prepare(rankings, evidence, limit=30):
    """Build local draft briefs from saved rankings and separately reviewed evidence."""
    prospects = []
    for row in sorted(rankings, key=lambda item: int(item["rank"]))[:limit]:
        proof = evidence.get(row["id"], {})
        prospects.append({
            "lead_id": row["id"], "priority": int(row["rank"]), "business": row["name"],
            "phone": proof.get("phone"), "authorization": proof.get("authorization"),
            "hours": proof.get("hours", {}), "brief_verified": proof.get("brief_verified") is True,
            "context": {
                "lead_id": row["id"], "business_name": row["name"],
                "language": "en", "industry": row["industry"],
                "observations": [{
                    "fact": row["observation"], "source_url": row["url"], "checked_on": row["checked_on"]
                }],
                "opening": row["hook"], "pitch": row["solution"],
                "likely_objections": ["Already have a provider", "Need to understand cost",
                                      "Timing is inconvenient"],
                **(proof.get("context") or {}),
            },
        })
    return prospects


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS campaign(id TEXT PRIMARY KEY, plan TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS prospect(
            campaign_id TEXT REFERENCES campaign(id), lead_id TEXT, priority INTEGER, brief TEXT,
            PRIMARY KEY(campaign_id, lead_id));
        CREATE TABLE IF NOT EXISTS attempt(
            id TEXT PRIMARY KEY, campaign_id TEXT REFERENCES campaign(id), lead_id TEXT,
            phone TEXT NOT NULL UNIQUE, day TEXT, started REAL, ended REAL, state TEXT NOT NULL,
            reserved_usd INTEGER, reserved_inr INTEGER, actual_usd INTEGER, actual_inr INTEGER,
            result TEXT, UNIQUE(campaign_id, lead_id));
        CREATE UNIQUE INDEX IF NOT EXISTS campaign_one_open ON attempt((1)) WHERE ended IS NULL;
        CREATE TABLE IF NOT EXISTS exclusion(phone TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS campaign_event(at REAL, campaign_id TEXT, lead_id TEXT, reason TEXT,
            UNIQUE(campaign_id, lead_id, reason));
    """)
    return db


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def stage(db, campaign_id, plan, prospects):
    if not 20 <= len(prospects) <= 30 or not 1 <= plan["attempt_limit"] <= len(prospects):
        raise ValueError("Stage 20–30 prospects and an explicit attempt limit")
    if plan["target"] < 1 or plan["cooldown_seconds"] < 180:
        raise ValueError("Invalid interaction target or cooldown")
    if plan["target"] > plan["attempt_limit"] or plan["min_user_turns"] < 1:
        raise ValueError("Target and interaction threshold must fit the attempt limit")
    for key in ("usd", "inr"):
        reserve, daily = plan["reserve_" + key], plan["daily_" + key]
        if type(reserve) is not int or type(daily) is not int or not 0 < reserve <= daily:
            raise ValueError("Invalid reserve or daily limit")
    start, end = (time.fromisoformat(plan[k]) for k in ("start", "end"))
    if not time(9) <= start < end <= time(21) or not 120 <= plan["max_seconds"] <= 480:
        raise ValueError("Invalid calling window or maximum duration")
    with transaction(db):
        db.execute("INSERT INTO campaign VALUES (?,?)", (campaign_id, json_text(plan)))
        db.executemany("INSERT INTO prospect VALUES (?,?,?,?)", (
            (campaign_id, p["lead_id"], p["priority"], json_text(p)) for p in prospects
        ))


def campaign_plan(db, campaign_id):
    row = db.execute("SELECT plan FROM campaign WHERE id=?", (campaign_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown campaign")
    return json.loads(row["plan"])


def fingerprint(db, campaign_id):
    briefs = db.execute("SELECT brief FROM prospect WHERE campaign_id=? ORDER BY lead_id", (campaign_id,))
    data = [campaign_id, campaign_plan(db, campaign_id), [json.loads(r[0]) for r in briefs]]
    return hashlib.sha256(json_text(data).encode()).hexdigest()


def eligibility(db, prospect, when, through, excluded, route):
    phone = prospect.get("phone")
    if not valid_phone(phone):
        return "number_unverified"
    if (phone in excluded or prospect["lead_id"] in excluded
            or db.execute("SELECT 1 FROM exclusion WHERE phone=?", (phone,)).fetchone()):
        return "excluded_or_previously_attempted"
    if db.execute("SELECT 1 FROM attempt WHERE phone=? OR lead_id=?",
                  (phone, prospect["lead_id"])).fetchone():
        return "previously_attempted"
    proof = prospect.get("authorization") or {}
    if not (prospect.get("brief_verified") and proof.get("phone") == phone
            and proof.get("scope") == SCOPE and proof.get("evidence_ref")
            and proof.get("identity_ref") and proof.get("dnc_check_ref") and proof.get("route") == route
            and proof.get("verified_at") and proof.get("expires_at")
            and instant(proof["verified_at"]) <= when.timestamp() < instant(proof["expires_at"])
            and through.timestamp() <= instant(proof["expires_at"])):
        return "authorization_or_brief_unverified"
    if not any(time.fromisoformat(a) <= when.time() and through.time() <= time.fromisoformat(b)
               for a, b in prospect.get("hours", {}).get(str(when.weekday()), [])):
        return "outside_business_hours"
    return None


def counters(db, campaign_id, plan):
    rows = db.execute("SELECT state,result FROM attempt WHERE campaign_id=?", (campaign_id,))
    totals = dict(attempts=0, answered=0, automated=0, human=0, substantive=0, interested=0,
                  callbacks=0, opt_outs=0)
    for row in rows:
        totals["attempts"] += row["state"] != "setup_failed"
        result = json.loads(row["result"] or "{}")
        outcome = result.get("outcome")
        human = outcome == "human"
        totals["answered"] += outcome in {"human", "automated", "answered_unknown"}
        totals["automated"] += outcome == "automated"
        totals["human"] += human
        totals["substantive"] += (human and result.get("user_turns", 0) >= plan["min_user_turns"]
                                  and (not plan.get("require_sales_topic", True)
                                       or result.get("sales_topic") is True))
        totals["interested"] += human and result.get("interested") is True
        totals["callbacks"] += human and bool(result.get("callback_ref"))
        totals["opt_outs"] += result.get("opt_out") is True
    return totals


def claim(db, campaign_id, when, funds, excluded=(), dry_run=False):
    when = when.astimezone(IST)
    plan = campaign_plan(db, campaign_id)
    timestamp = when.timestamp()
    through = when + timedelta(seconds=plan["max_seconds"] + 100)
    day = when.date().isoformat()
    with transaction(db):
        if db.execute("SELECT 1 FROM attempt WHERE ended IS NULL").fetchone():
            return None, "unresolved_call"
        if not (day == plan["date"] == through.date().isoformat()
                and time.fromisoformat(plan["start"]) <= when.time()
                and through.time() <= time.fromisoformat(plan["end"])):
            return None, "campaign_window"
        if db.execute("SELECT COUNT(*) FROM attempt WHERE campaign_id=?", (campaign_id,)).fetchone()[0] >= plan["attempt_limit"]:
            return None, "attempt_limit"
        if counters(db, campaign_id, plan)["substantive"] >= plan["target"]:
            return None, "conversation_target"
        last = db.execute("SELECT MAX(ended) FROM attempt").fetchone()[0]
        if last is not None and timestamp < last + plan["cooldown_seconds"]:
            return None, "cooldown"
        spend = db.execute("""SELECT COALESCE(SUM(COALESCE(actual_usd,reserved_usd)),0),
            COALESCE(SUM(COALESCE(actual_inr,reserved_inr)),0) FROM attempt WHERE day=?""", (day,)).fetchone()
        if any(type(funds[k]) is not int or min(funds[k], plan["daily_"+k]-spend[i]) < plan["reserve_"+k]
               for i, k in enumerate(("usd", "inr"))):
            return None, "insufficient_budget"
        rows = db.execute("SELECT brief FROM prospect WHERE campaign_id=? ORDER BY priority, lead_id",
                          (campaign_id,)).fetchall()
        for row in rows:
            p = json.loads(row[0])
            reason = eligibility(db, p, when, through, excluded, plan["route"])
            if reason:
                db.execute("INSERT OR IGNORE INTO campaign_event VALUES (?,?,?,?)",
                           (timestamp, campaign_id, p["lead_id"], reason))
                continue
            key = hashlib.sha256(json_text([campaign_id, p["lead_id"], p["phone"]]).encode()).hexdigest()[:32]
            db.execute("""INSERT INTO attempt(id,campaign_id,lead_id,phone,day,started,state,
                reserved_usd,reserved_inr) VALUES (?,?,?,?,?,?,?,?,?)""",
                       (key, campaign_id, p["lead_id"], p["phone"], day, timestamp,
                        "simulated" if dry_run else "claimed", plan["reserve_usd"], plan["reserve_inr"]))
            return (key, p), "claimed"
        return None, "no_eligible_prospects"


def mark_dispatch(db, key, details=None):
    with transaction(db):
        if db.execute("UPDATE attempt SET state='dispatching', result=? WHERE id=? AND state='claimed'",
                      (json_text(details or {}), key)).rowcount != 1:
            raise ValueError("Dispatch key has already been used")


def settle(db, key, when, result, actual_usd=None, actual_inr=None):
    """Apply confirmed outcome and optional verified charges, with safe replay."""
    outcome = result.get("outcome")
    if (outcome not in OUTCOMES or not result.get("outcome_ref")
            or type(result.get("user_turns", 0)) is not int or result.get("user_turns", 0) < 0):
        raise ValueError("An evidenced terminal outcome is required")
    if any(x is not None and (type(x) is not int or x < 0) for x in (actual_usd, actual_inr)):
        raise ValueError("Charges must be non-negative whole minor units")
    if (actual_usd is not None or actual_inr is not None) and not result.get("billing_ref"):
        raise ValueError("Verified charges require a billing reference")
    with transaction(db):
        row = db.execute("SELECT * FROM attempt WHERE id=?", (key,)).fetchone()
        if row is None or when.timestamp() < row["started"]:
            raise ValueError("Unknown attempt or invalid end time")
        prior = json.loads(row["result"] or "{}")
        if row["ended"] is not None:
            old = prior.get("outcome")
            if old != outcome and not (old == "answered_unknown" and outcome in {"human", "automated"}):
                raise ValueError("Terminal outcomes cannot be overwritten")
            if any(row[k] is not None and v is not None and row[k] != v
                   for k, v in (("actual_usd", actual_usd), ("actual_inr", actual_inr))):
                raise ValueError("Verified charges conflict with the ledger")
        result = {**prior, **result, "opt_out": prior.get("opt_out") is True or result.get("opt_out") is True}
        db.execute("""UPDATE attempt SET state=?, ended=COALESCE(ended, ?), result=?,
            actual_usd=COALESCE(actual_usd,?), actual_inr=COALESCE(actual_inr,?) WHERE id=?""",
                   ("setup_failed" if row["state"] == "setup_failed" else "terminal",
                    when.timestamp(), json_text(result), actual_usd, actual_inr, key))
        if result["opt_out"]:
            db.execute("INSERT OR IGNORE INTO exclusion VALUES (?)", (row["phone"],))


def summary(db, campaign_id):
    plan = campaign_plan(db, campaign_id)
    attempts = []
    for row in db.execute("""SELECT id,lead_id,started,ended,state,result,reserved_usd,reserved_inr,actual_usd,actual_inr
        FROM attempt WHERE campaign_id=? ORDER BY started""", (campaign_id,)):
        attempts.append({**dict(row), "result": json.loads(row["result"] or "{}")})
    briefs = [json.loads(r[0]) for r in db.execute(
        "SELECT brief FROM prospect WHERE campaign_id=? ORDER BY priority,lead_id", (campaign_id,))]
    preview = [{"lead_id": b["lead_id"], "business": b["business"], "priority": b["priority"],
                "evidence": "pending" if not b["authorization"] else "present"}
               for b in briefs]
    return {"target": plan["target"], "counts": counters(db, campaign_id, plan), "attempts": attempts,
            "queue": preview, "fingerprint": fingerprint(db, campaign_id),
            "decisions": [dict(row) for row in db.execute(
                "SELECT lead_id,reason FROM campaign_event WHERE campaign_id=? ORDER BY at", (campaign_id,))]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--id", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("prepare")
    preflight.add_argument("--rankings", required=True, type=Path)
    preflight.add_argument("--evidence", type=Path)
    preflight.add_argument("--plan", required=True, type=Path)
    commands.add_parser("summary")
    reconcile = commands.add_parser("record")
    reconcile.add_argument("key")
    reconcile.add_argument("evidence", type=Path)
    live = commands.add_parser("run")
    live.add_argument("--approval", required=True, type=Path)
    live.add_argument("--pilot-db", required=True, type=Path)
    live.add_argument("--livekit-cli", required=True)
    args = parser.parse_args()
    db = connect(args.db)
    try:
        if args.command == "prepare":
            with args.rankings.open(encoding="utf-8-sig", newline="") as source:
                prospects = prepare(csv.DictReader(source), load(args.evidence) if args.evidence else {})
            stage(db, args.id, load(args.plan), prospects)
            print(json_text({"prepared": len(prospects), "fingerprint": fingerprint(db, args.id)}))
        elif args.command == "summary":
            print(json.dumps(summary(db, args.id), indent=2, ensure_ascii=False))
        elif args.command == "record":
            evidence = load(args.evidence)
            row = db.execute("SELECT campaign_id,state,ended FROM attempt WHERE id=?", (args.key,)).fetchone()
            if row is None or row[0] != args.id:
                raise ValueError("Attempt does not belong to this campaign")
            if row["ended"] is None and row["state"] != "unknown":
                raise ValueError("An active dispatch cannot be reconciled externally")
            settle(db, args.key, now(), evidence["result"], evidence.get("actual_usd"), evidence.get("actual_inr"))
        else:
            import asyncio
            from campaign_worker import run

            asyncio.run(run(db, args))
    finally:
        db.close()


if __name__ == "__main__":
    main()
