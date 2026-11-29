"""Verify a cloud agent joins an outbound room, without creating any SIP call."""

import asyncio
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from livekit import api

from make_test_call import AGENT_NAME


async def main():
    load_dotenv(Path(__file__).with_name(".env.local"))
    client = api.LiveKitAPI()
    room = "leadflow-warm-probe-" + uuid.uuid4().hex[:10]
    result = {"room": room, "at": datetime.now(timezone.utc).isoformat(), "sip_calls": 0}
    started = time.monotonic()
    try:
        created = await client.room.create_room(api.CreateRoomRequest(name=room, empty_timeout=60))
        result["room_id"] = created.sid
        await client.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(
            agent_name=AGENT_NAME, room=room,
            metadata=json.dumps({"outbound": True, "lead_id": room}),
        ))
        while time.monotonic() - started < 45:
            response = await client.room.list_participants(api.ListParticipantsRequest(room=room))
            if any(p.kind == api.ParticipantInfo.AGENT for p in response.participants):
                result["agent_join_seconds"] = round(time.monotonic() - started, 3)
                break
            await asyncio.sleep(0.5)
        else:
            raise TimeoutError("Cloud agent did not join within 45 seconds")
        await asyncio.sleep(4)
        response = await client.room.list_participants(api.ListParticipantsRequest(room=room))
        result["participants"] = [{"identity": p.identity, "kind": p.kind} for p in response.participants]
        result["status"] = "agent_joined_no_phone"
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = str(exc)
        raise
    finally:
        try:
            await client.room.delete_room(api.DeleteRoomRequest(room=room))
            result["room_deleted"] = True
        finally:
            await client.aclose()
            Path(__file__).with_name("warm-probe-v3.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
