"""Dial one authorized India test number, then start the deployed agent."""

import argparse
import asyncio
import json
import os
import re
import uuid
import time
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv
from livekit import api


AGENT_NAME = "leadflow-test-india"
SIP_TRUNK_ID = "ST_2u3yernDbxED"


async def make_call(number: str, lead_context: dict | None = None, max_duration_seconds: int = 150) -> dict:
    room = f"leadflow-test-{uuid.uuid4().hex[:12]}"
    client = api.LiveKitAPI()
    try:
        await client.room.create_room(api.CreateRoomRequest(name=room, empty_timeout=60))
        metadata = {**(lead_context or {}), "outbound": True}
        await client.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(
            agent_name=AGENT_NAME, room=room,
            metadata=json.dumps(metadata, ensure_ascii=False),
        ))
        # Start the cloud worker before ringing. The agent waits for the SIP
        # participant before saying its greeting; no customer hears a cold start.
        started = time.monotonic()
        while time.monotonic() - started < 45:
            participants = await client.room.list_participants(api.ListParticipantsRequest(room=room))
            if any(p.kind == api.ParticipantInfo.AGENT for p in participants.participants):
                break
            await asyncio.sleep(0.5)
        else:
            raise TimeoutError("Agent did not join within 45 seconds; no phone call placed")
        print(f"Dialing {number} in {room}.")
        dial_requested_at = datetime.now(timezone.utc).isoformat()
        participant = await client.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                sip_trunk_id=SIP_TRUNK_ID,
                sip_call_to=number,
                room_name=room,
                participant_identity="authorized_test_phone",
                participant_name="Authorized test call",
                wait_until_answered=True,
                ringing_timeout=timedelta(seconds=40),
                max_call_duration=timedelta(seconds=min(300, max_duration_seconds)),
            )
        )
        print(f"Call answered. SIP participant: {participant.participant_id}")
        answer_returned_at = datetime.now(timezone.utc).isoformat()
        print("Warm agent is connected; greeting should start shortly.")
        return {"room": room, "participant_id": participant.participant_id,
                "dial_requested_at": dial_requested_at, "answer_api_returned_at": answer_returned_at,
                "status": "answered", "number": number}
    except Exception:
        # An unanswered call or failed agent dispatch must not leave a paid room running.
        with suppress(Exception):
            await client.room.delete_room(api.DeleteRoomRequest(room=room))
        raise
    finally:
        await client.aclose()


def main() -> None:
    load_dotenv(Path(__file__).with_name(".env.local"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("number", help="Freshly confirmed Indian number in +91 E.164 format")
    parser.add_argument("--context-file", type=Path, help="Approved business context JSON; never raw website instructions")
    args = parser.parse_args()
    if not re.fullmatch(r"\+91[6-9]\d{9}", args.number):
        parser.error("Number must be an Indian mobile in +91 E.164 format")
    for key in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        if not os.environ.get(key):
            parser.error(f"Missing {key} environment variable")
    context = {}
    if args.context_file:
        context = json.loads(args.context_file.read_text(encoding="utf-8-sig"))
        if not isinstance(context, dict):
            parser.error("Context must be a JSON object")
    asyncio.run(make_call(args.number, context))


if __name__ == "__main__":
    main()
