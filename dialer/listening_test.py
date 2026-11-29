"""One owner-confirmed listening test. Does nothing without explicit CLI confirmation."""
import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from make_test_call import make_call

ROOT = Path(__file__).resolve().parent
ATTEMPT = ROOT / "listening-test-v3-attempt.json"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--confirm-number", required=True)
    parser.add_argument("--confirmation", required=True)
    args = parser.parse_args()
    load_dotenv(ROOT / ".env.local")
    authorized_number = os.getenv("LEADFLOW_AUTHORIZED_TEST_PHONE")
    if not authorized_number or args.confirm_number != authorized_number or args.confirmation != "CALL ONCE NOW":
        parser.error("Fresh explicit authorization for the specified owner number is required")
    record = {"started_at": datetime.now(timezone.utc).isoformat(), "number": args.confirm_number, "status": "attempt_started"}
    with ATTEMPT.open("x", encoding="utf-8") as stream:
        json.dump(record, stream)
    try:
        result = asyncio.run(make_call(args.confirm_number, {"lead_id": "owner-listening-v3", "business_name": "Demo dental clinic", "industry": "dental clinic", "relevant_service": "booking and enquiry automation", "approved_sales_angle": "reduce repetitive appointment enquiries", "observations": []}, max_duration_seconds=300))
        record.update(result)
    except Exception as error:
        record.update(status="failed", error_type=type(error).__name__, error=str(error))
        raise
    finally:
        ATTEMPT.write_text(json.dumps(record, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
