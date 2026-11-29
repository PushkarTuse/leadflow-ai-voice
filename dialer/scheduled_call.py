"""One authorized call, only inside its scheduled five-minute window."""

import argparse
import asyncio
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

from make_test_call import make_call

ROOT = Path(__file__).resolve().parent
TARGET = datetime(2026, 11, 28, 23, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
NUMBER = os.getenv("LEADFLOW_AUTHORIZED_TEST_PHONE", "")
STATE = ROOT / "call-2026-11-28.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Inspect schedule; never dial")
    args = parser.parse_args()
    now = datetime.now(TARGET.tzinfo)
    allowed = TARGET <= now < TARGET + timedelta(minutes=5)
    if args.check:
        print(json.dumps({"target": TARGET.isoformat(), "number": NUMBER,
                          "in_window": allowed, "already_attempted": STATE.exists()}))
        return
    if not allowed:
        raise SystemExit("Outside authorized call window; no call placed.")
    setup = ROOT / "SETUP_STATUS.md"
    if not setup.exists() or not setup.read_text(encoding="utf-8").startswith("Setup status: READY"):
        raise SystemExit("Setup is incomplete; no call placed.")
    load_dotenv(ROOT / ".env.local")
    number = NUMBER or os.getenv("LEADFLOW_AUTHORIZED_TEST_PHONE")
    if not number:
        raise SystemExit("An independently authorized LEADFLOW_AUTHORIZED_TEST_PHONE is required")
    # Exclusive creation prevents retries or concurrent schedulers from dialing twice.
    try:
        with STATE.open("x", encoding="utf-8") as stream:
            json.dump({"status": "attempt_started", "at": now.isoformat()}, stream)
    except FileExistsError:
        raise SystemExit("This scheduled call was already attempted; no repeat call.")
    result = {"at": now.isoformat(), "number": number}
    try:
        asyncio.run(make_call(number))
        result["status"] = "answered_and_agent_dispatched"
    except Exception as error:
        result.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        STATE.write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
