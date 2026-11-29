import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from livekit import api
from make_test_call import make_call


class WarmCallerTests(unittest.IsolatedAsyncioTestCase):
    def client(self, ready):
        client = Mock()
        client.room.create_room = AsyncMock()
        client.room.list_participants = AsyncMock(return_value=SimpleNamespace(participants=[SimpleNamespace(kind=api.ParticipantInfo.AGENT)] if ready else []))
        client.room.delete_room = AsyncMock()
        client.agent_dispatch.create_dispatch = AsyncMock()
        client.sip.create_sip_participant = AsyncMock(return_value=SimpleNamespace(participant_id="test-sip"))
        client.aclose = AsyncMock()
        return client

    async def test_warms_before_dialing(self):
        client = self.client(True)
        with patch("make_test_call.api.LiveKitAPI", return_value=client):
            result = await make_call("+911000000001")
        names = [str(x).split("(")[0] for x in client.mock_calls]
        self.assertLess(names.index("call.agent_dispatch.create_dispatch"), names.index("call.sip.create_sip_participant"))
        self.assertEqual(result["status"], "answered")

    async def test_no_phone_call_when_agent_does_not_warm(self):
        client = self.client(False)
        with patch("make_test_call.api.LiveKitAPI", return_value=client), patch("make_test_call.time.monotonic", side_effect=[0, 50]):
            with self.assertRaises(TimeoutError):
                await make_call("+911000000001")
        client.sip.create_sip_participant.assert_not_awaited()
        client.room.delete_room.assert_awaited_once()
