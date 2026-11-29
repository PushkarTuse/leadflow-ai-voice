import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from agent import LeadFlowAgent, can_check_silence, log_session_report
from conversation import CallState, explicit_opt_out, instructions, speech_language
from voice_settings import OPENING, SPEED, TTS_MODEL, VOICE, opening_cache


@pytest.mark.asyncio
async def test_slower_pace_survives_language_switch_until_reset():
    agent = LeadFlowAgent(CallState(), Mock())
    agent.update_instructions = AsyncMock()
    result = await agent.set_speech_pace(slower=True)
    assert result["speed"] == max(0.5, SPEED * 0.85)
    await agent.set_language("hi")
    assert agent.state.slower_speech is True
    assert agent.speaker.update_options.call_args.kwargs == {"language": "hi"}
    await agent.set_speech_pace(slower=False)
    assert agent.speaker.update_options.call_args.kwargs == {
        "extra_kwargs": {"speed": SPEED}
    }


def test_silence_probe_requires_away_listener_and_idle_playout():
    agent = Mock(greeting_started=True, ending=False)
    session = Mock(user_state="away", agent_state="listening", current_speech=None)
    assert can_check_silence(session, agent)
    for agent_state in ("thinking", "speaking"):
        session.agent_state = agent_state
        assert not can_check_silence(session, agent)
    session.agent_state = "listening"
    session.user_state = "speaking"
    assert not can_check_silence(session, agent)
    session.user_state = "away"
    session.current_speech = Mock()
    session.current_speech.done.return_value = False
    assert not can_check_silence(session, agent)


def test_opening_cache_invalidates_when_voice_changes(tmp_path):
    (tmp_path / "opening.wav").write_bytes(b"test")
    manifest = {
        "text": OPENING,
        "voice": VOICE,
        "model": TTS_MODEL,
        "speed": SPEED,
        "sample_rate": 24000,
    }
    (tmp_path / "opening.json").write_text(json.dumps(manifest))
    assert opening_cache(tmp_path)
    manifest["voice"] = "different-voice"
    (tmp_path / "opening.json").write_text(json.dumps(manifest))
    assert opening_cache(tmp_path) is None


@pytest.mark.asyncio
async def test_outbound_greeting_handles_cancelled_room_without_speaking():
    job = Mock()
    job.wait_for_participant = AsyncMock(
        side_effect=RuntimeError("room disconnected while waiting for participant")
    )
    job.room.isconnected.return_value = False
    agent = LeadFlowAgent(CallState(outbound=True), Mock(), job)
    await agent.on_enter()
    assert not agent.greeting_started
    job.wait_for_participant.assert_awaited_once_with(identity="authorized_test_phone")


@pytest.mark.asyncio
async def test_outbound_greeting_does_not_hide_errors_in_connected_room():
    job = Mock()
    job.wait_for_participant = AsyncMock(side_effect=RuntimeError("unexpected failure"))
    job.room.isconnected.return_value = True
    agent = LeadFlowAgent(CallState(outbound=True), Mock(), job)
    with pytest.raises(RuntimeError, match="unexpected failure"):
        await agent.on_enter()


@pytest.mark.asyncio
async def test_phone_must_answer_before_greeting_can_start(monkeypatch):
    participant = Mock(attributes={"sip.callStatus": "dialing"})
    job = Mock()
    job.wait_for_participant = AsyncMock(return_value=participant)
    job.room.isconnected.return_value = True
    agent = LeadFlowAgent(CallState(outbound=True), Mock(), job)

    async def answer_after_poll(delay):
        assert not agent.greeting_started
        assert delay == 0.05
        participant.attributes["sip.callStatus"] = "active"

    monkeypatch.setattr("agent.asyncio.sleep", answer_after_poll)
    assert await agent.wait_for_phone_answer()


@pytest.mark.asyncio
async def test_hung_up_phone_does_not_start_greeting():
    job = Mock()
    job.wait_for_participant = AsyncMock(
        return_value=Mock(attributes={"sip.callStatus": "hangup"})
    )
    job.room.isconnected.return_value = True
    agent = LeadFlowAgent(CallState(outbound=True), Mock(), job)
    assert not await agent.wait_for_phone_answer()


async def callback_request(
    agent,
    consent,
    time="unspecified",
    interest="unspecified",
    reason="",
    questions="",
    context="",
    time_confirmed=True,
    update_existing=False,
):
    return await LeadFlowAgent.request_founder_callback._func(
        agent,
        consent,
        time,
        interest,
        reason,
        questions,
        context,
        time_confirmed,
        update_existing,
    )


def test_founders_are_verified_company_facts_not_lead_overrides():
    state = CallState.from_metadata('{"founders":["Someone Else"]}')
    prompt = instructions(state)
    assert "Pushkar Tuse" in prompt and "Aditya Achuthan" in prompt
    assert "Someone Else" not in prompt


@pytest.mark.asyncio
async def test_callback_without_time_preference_asks_before_saving():
    class TestAgent(LeadFlowAgent):
        @property
        def session(self):
            return self.test_session

    agent = TestAgent(CallState(), Mock())
    agent.test_session = Mock(say=AsyncMock())
    result = await callback_request(agent, True, time_confirmed=False)
    assert not result["saved"] and result["needs_time_preference"]
    assert agent.state.callback is None and agent.state.callback_time_pending
    agent.test_session.say.assert_awaited_once()
    assert "Indian Standard Time" in agent.test_session.say.call_args.args[0]
    await callback_request(agent, True, time_confirmed=False)
    agent.test_session.say.assert_awaited_once()
    result = await callback_request(agent, True, "tomorrow 3 PM IST")
    assert result["saved"] and not agent.state.callback_time_pending
    assert result["preferred_time_ist"] == "tomorrow 3 PM IST"


@pytest.mark.asyncio
async def test_explicit_no_time_preference_can_be_saved():
    agent = LeadFlowAgent(CallState(), Mock())
    result = await callback_request(agent, True, time_confirmed=True)
    assert result["saved"] and result["preferred_time_ist"] == "unspecified"


@pytest.mark.asyncio
async def test_status_retry_preserves_details_but_explicit_change_can_update():
    agent = LeadFlowAgent(CallState(), Mock())
    agent.audit = Mock()
    await callback_request(
        agent, True, "Monday 3 PM IST", "human_requested", "wants a person"
    )
    status = await callback_request(
        agent, True, "Monday 3 PM IST", "interested", "paraphrased reason"
    )
    assert status["already_saved"]
    assert (
        status["interest_level"] == "human_requested"
        and status["reason"] == "wants a person"
    )
    agent.audit.assert_called_once()
    changed = await callback_request(
        agent, True, "Tuesday 4 PM IST", update_existing=True
    )
    assert changed["preferred_time_ist"] == "Tuesday 4 PM IST"
    assert agent.audit.call_count == 2


@pytest.mark.parametrize("phrase", ['हिंदी മലയാളം "quoted" \\ text ', "😀"])
def test_large_multilingual_session_report_survives_cli_line_limit(caplog, phrase):
    report = {"conversation": [phrase * 7000]}
    with caplog.at_level("INFO", logger="leadflow"):
        log_session_report(report, "test-job")
    chunks = []
    for record in caplog.records:
        message = record.getMessage()
        # Include the worst-case ASCII escaping of the runtime JSON envelope.
        assert len(json.dumps({"message": message}).encode()) + 2000 < 65536
        chunks.append(json.loads(message.split(" ", 1)[1]))
    assert len(chunks) > 1
    assert all(c["report_id"] == "test-job" for c in chunks)
    assert (
        json.loads(
            "".join(c["payload"] for c in sorted(chunks, key=lambda c: c["index"]))
        )
        == report
    )


def test_explicit_optout_is_distinct_from_robotic_voice_objection():
    assert explicit_opt_out("Stop calling me. Remove my number.")
    assert explicit_opt_out("Please don't call me again")
    assert not explicit_opt_out("You sound robotic and I don't trust you")
    assert not explicit_opt_out("Could a founder call me tomorrow?")
    assert not explicit_opt_out("Don't stop calling me")
    assert explicit_opt_out("ഇനി വിളിക്കരുത്")
    assert explicit_opt_out("पुन्हा फोन करू नका")


def test_portable_context_fields_are_preserved_without_raw_commands():
    state = CallState.from_metadata(
        '{"relevant_service":"booking automation","approved_sales_angle":"simpler appointments","preferred_language":"hi-en","supporting_urls":["https://example.com","javascript:bad"]}'
    )
    assert state.relevant_service == "booking automation"
    assert state.language == "hi" and state.preferred_language == "hi-en"
    assert state.supporting_urls == ["https://example.com"]


@pytest.mark.asyncio
async def test_callback_details_survive_repeat_confirmation():
    agent = LeadFlowAgent(CallState(), Mock())
    agent.audit = Mock()
    request = callback_request
    first = await request(
        agent,
        True,
        "Monday afternoon IST",
        "human_requested",
        "wants a person",
        "How does booking work?",
        "dental clinic",
    )
    again = await request(agent, True)
    assert first["reason"] == "wants a person" and again["already_saved"]
    assert again["questions_asked"] == "How does booking work?"
    agent.audit.assert_called_once()


def test_tts_language_follows_actual_reply_script():
    assert speech_language("Fair point, I am an AI assistant.", "hi") == "en"
    assert speech_language("जी बिल्कुल।", "en") == "hi"
    assert speech_language("തീർച്ചയായും", "en") == "ml"
    assert speech_language("வணக்கம்", "en") == "ta"
    assert speech_language("नमस्कार", "mr") == "mr"
    assert speech_language("Ab hum Hinglish mein baat karenge", "hi") == "hi"


def test_context_rejects_unverified_findings_and_bad_metadata():
    assert CallState.from_metadata("[]").observations == []
    assert CallState.from_metadata("broken").business_name == "your business"
    s = CallState.from_metadata(
        '{"observations":[{"fact":"bad","verified":false,"source_url":"https://example.com"},{"fact":"Menu link missing","verified":true,"source_url":"https://example.com/menu"}]}'
    )
    assert [x["fact"] for x in s.observations] == ["Menu link missing"]


@pytest.mark.asyncio
async def test_callback_requires_consent_and_optout_cancels_it():
    state = CallState()
    agent = LeadFlowAgent(state, Mock())
    request = callback_request
    result = await request(agent, False)
    assert not result["saved"] and state.callback is None
    result = await request(agent, True, "tomorrow afternoon IST")
    assert result["saved"] and not result["appointment_booked"]
    assert state.callback["preferred_time_ist"] == "tomorrow afternoon IST"
    await LeadFlowAgent.record_do_not_call._func(agent)
    assert state.callback is None and state.do_not_call
    assert not (await request(agent, True))["saved"]


@pytest.mark.asyncio
async def test_same_callback_request_does_not_create_duplicate_outcome():
    agent = LeadFlowAgent(CallState(), Mock())
    agent.audit = Mock()
    request = callback_request
    await request(agent, True, "tomorrow afternoon IST")
    duplicate = await request(agent, True, "tomorrow afternoon IST")
    assert duplicate["saved"] and duplicate["already_saved"]
    agent.audit.assert_called_once_with("callback_requested")


@pytest.mark.asyncio
async def test_language_switch_changes_language_only():
    tts = Mock()
    state = CallState()
    agent = LeadFlowAgent(state, tts)
    result = await LeadFlowAgent.set_language._func(agent, "ml")
    tts.update_options.assert_called_once_with(language="ml")
    assert not result["voice_changed"] and state.language == "ml"


@pytest.mark.asyncio
async def test_cannot_finish_as_callback_without_saved_request():
    agent = LeadFlowAgent(CallState(), Mock())
    result = await LeadFlowAgent.finish_call._func(agent, Mock(), "callback_confirmed")
    assert not result["ended"]


@pytest.mark.asyncio
async def test_close_plays_one_goodbye_before_deleting_room():
    class TestAgent(LeadFlowAgent):
        @property
        def session(self):
            return self.test_session

    job = Mock()
    job.room.isconnected.return_value = True
    job.room.name = "test-only"
    job.api.room.delete_room = AsyncMock()
    agent = TestAgent(CallState(), Mock(), job)
    agent.test_session = Mock()
    agent.test_session.say = AsyncMock()
    await agent.close("stop_requested")
    await agent.close("stop_requested")
    agent.test_session.say.assert_awaited_once()
    job.api.room.delete_room.assert_awaited_once()


@pytest.mark.asyncio
async def test_post_close_model_speech_is_not_synthesized():
    agent = LeadFlowAgent(CallState(), Mock())
    agent.ending = True
    agent.closing_text = "Thank you for your time. Goodbye."

    async def unwanted():
        yield "I've removed your number from the list."

    assert [frame async for frame in agent.tts_node(unwanted(), None)] == []
