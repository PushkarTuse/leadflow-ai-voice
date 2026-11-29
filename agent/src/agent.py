import asyncio
import json
import logging
import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Literal

from dotenv import load_dotenv
from livekit import api
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    RunContext,
    UserStateChangedEvent,
    cli,
    function_tool,
    inference,
    room_io,
)
from livekit.agents.utils.audio import audio_frames_from_file
from livekit.plugins import ai_coustics

from conversation import (
    CALLBACK_TIME_QUESTIONS,
    SILENCE_MESSAGES,
    CallState,
    explicit_opt_out,
    instructions,
    speech_language,
)
from voice_settings import (
    MODEL,
    OPENING,
    PREFIX_CHARS,
    SPEED,
    TTS_MODEL,
    VOICE,
    opening_cache,
)

load_dotenv(".env.local")
logger = logging.getLogger("leadflow")


class LeadFlowAgent(Agent):
    def __init__(
        self, state: CallState, tts: inference.TTS, job: JobContext | None = None
    ):
        super().__init__(instructions=instructions(state))
        self.state, self.speaker, self.job = state, tts, job
        self.ending = False
        self.first_audio = True
        self.greeting_started = False
        self.closing_text = ""
        self.closing_audio_used = False

    def audit(self, event: str):
        logger.info(
            "LEADFLOW_OUTCOME %s",
            json.dumps({"event": event, **asdict(self.state)}, ensure_ascii=False),
        )

    async def tts_node(self, text, model_settings):
        # Buffer a short sentence to select pronunciation before the TTS stream
        # snapshots its options. The voice ID never changes.
        chunks = text.__aiter__()
        prefix = ""
        async for chunk in chunks:
            prefix += chunk
            if len(prefix) >= PREFIX_CHARS or any(c in prefix for c in ".!?।"):
                break
        if not prefix:
            return
        if self.ending:
            if self.closing_audio_used or not self.closing_text.startswith(prefix):
                return
            self.closing_audio_used = True
        language = speech_language(prefix, self.state.language)
        self.speaker.update_options(language=language)
        logger.info("LEADFLOW_TTS_LANGUAGE %s", language)

        async def joined():
            yield prefix
            async for chunk in chunks:
                yield chunk

        async for frame in Agent.default.tts_node(self, joined(), model_settings):
            if self.first_audio:
                self.first_audio = False
                logger.info(
                    "LEADFLOW_FIRST_AUDIO %s",
                    json.dumps(
                        {
                            "at": datetime.now(timezone.utc).isoformat(),
                            "lead_id": self.state.lead_id,
                        }
                    ),
                )
            yield frame

    async def wait_for_phone_answer(self) -> bool:
        if self.job:
            try:
                participant = await self.job.wait_for_participant(
                    identity="authorized_test_phone"
                )
            except RuntimeError:
                # An unanswered or cancelled call can close the room while the
                # greeting is waiting. Never greet after that normal teardown.
                if not self.job.room.isconnected():
                    logger.info("Outbound room closed before the phone joined")
                    return False
                raise
            # SIP joins the room while dialing. Only active means answered;
            # otherwise the cached opening could play into the ringing leg.
            deadline = time.monotonic() + 45
            while participant.attributes.get("sip.callStatus") != "active":
                if (
                    not self.job.room.isconnected()
                    or participant.attributes.get("sip.callStatus") == "hangup"
                    or time.monotonic() >= deadline
                ):
                    logger.info("Outbound phone did not become active")
                    return False
                await asyncio.sleep(0.05)
        return True

    async def on_enter(self):
        if self.state.outbound and not await self.wait_for_phone_answer():
            return
        self.greeting_started = True
        cache = opening_cache()
        if cache:

            async def opening_audio():
                async for frame in audio_frames_from_file(
                    str(cache[0]), sample_rate=cache[1], num_channels=1
                ):
                    if self.first_audio:
                        self.first_audio = False
                        logger.info(
                            "LEADFLOW_FIRST_AUDIO %s",
                            json.dumps(
                                {
                                    "at": datetime.now(timezone.utc).isoformat(),
                                    "lead_id": self.state.lead_id,
                                    "cached": True,
                                }
                            ),
                        )
                    yield frame

            await self.session.say(
                OPENING, audio=opening_audio(), allow_interruptions=True
            )
        else:
            await self.session.say(OPENING, allow_interruptions=True)

    @function_tool
    async def set_language(self, language: Literal["en", "hi", "ml", "ta", "mr"]):
        """Change the speaking language when requested; the speaker's voice stays fixed."""
        self.speaker.update_options(language=language)
        self.state.language = language
        await self.update_instructions(instructions(self.state))
        return {"language": language, "voice_changed": False}

    @function_tool
    async def set_speech_pace(self, slower: bool):
        """Use a slower voice when asked. Restore the usual pace only when asked."""
        self.state.slower_speech = slower
        speed = max(0.5, SPEED * 0.85) if slower else SPEED
        self.speaker.update_options(extra_kwargs={"speed": speed})
        return {"slower": slower, "speed": speed}

    @function_tool
    async def request_founder_callback(
        self,
        consent_confirmed: bool,
        preferred_time_ist: str,
        interest_level: Literal[
            "interested", "considering", "human_requested", "unspecified"
        ],
        reason: str,
        questions_asked: str,
        business_context: str,
        time_preference_confirmed: bool,
        update_existing: bool = False,
    ):
        """After consent, pass time_preference_confirmed=false if no time was supplied: this tool asks the time question without saving. True means a supplied preference or explicit no preference. Set update_existing=true ONLY for an explicit requested change, never for status checks. Not a booking."""
        if not consent_confirmed or self.state.do_not_call:
            return {"saved": False, "reason": "No consent or listener opted out"}
        if self.state.callback and not update_existing:
            return {
                "saved": True,
                "already_saved": True,
                "appointment_booked": False,
                **self.state.callback,
            }
        if not time_preference_confirmed and self.state.callback:
            return {
                "saved": True,
                "already_saved": True,
                "appointment_booked": False,
                **self.state.callback,
            }
        if not time_preference_confirmed or not preferred_time_ist.strip():
            already_asked = self.state.callback_time_pending
            self.state.callback_time_pending = True
            self.state.outcome = "callback_time_pending"
            await self.update_instructions(instructions(self.state))
            if not already_asked:
                self.audit("callback_time_requested")
                await self.session.say(
                    CALLBACK_TIME_QUESTIONS[self.state.language],
                    allow_interruptions=True,
                )
            return {
                "saved": False,
                "needs_time_preference": True,
                "question_already_spoken": True,
                "appointment_booked": False,
                "next_step": "Wait for the caller's day/time preference or explicit no preference, then call again with time_preference_confirmed=true",
            }
        details = {
            "preferred_time_ist": preferred_time_ist[:200],
            "time_preference_confirmed": True,
            "interest_level": interest_level,
            "reason": reason[:400],
            "questions_asked": questions_asked[:600],
            "business_context": business_context[:600],
        }
        if self.state.callback:
            for key, value in details.items():
                if value in ("", "unspecified"):
                    details[key] = self.state.callback.get(key, value)
        if self.state.callback and all(
            self.state.callback.get(k) == v for k, v in details.items()
        ):
            return {
                "saved": True,
                "already_saved": True,
                "appointment_booked": False,
                **self.state.callback,
            }
        self.state.callback = {
            "consent": True,
            **details,
            "status": "requested",
            "fulfilment": "manual_founder_review",
        }
        self.state.callback_time_pending = False
        self.state.outcome = "callback_requested"
        self.audit("callback_requested")
        await self.update_instructions(instructions(self.state))
        return {
            "saved": True,
            "appointment_booked": False,
            "queue": "LiveKit session and outcome log",
            "next_step": "Repeat the saved preference and say a founder still needs to confirm availability. Do not promise a call in that window.",
            **self.state.callback,
        }

    @function_tool
    async def record_do_not_call(self):
        """Record an explicit request for no more calls. Cancels callback permission."""
        self.mark_opt_out()
        return {"do_not_call": True, "callback_cancelled": True}

    def mark_opt_out(self):
        self.state.outcome = "do_not_call"
        self.state.do_not_call = True
        self.state.callback = None
        self.state.callback_time_pending = False
        self.audit("do_not_call")

    @function_tool
    async def finish_call(
        self,
        context: RunContext,
        reason: Literal["stop_requested", "declined", "callback_confirmed", "goodbye"],
    ):
        """End after explicit refusal/stop/goodbye or a saved callback; not for skepticism."""
        if reason == "callback_confirmed" and not self.state.callback:
            return {"ended": False, "reason": "No saved callback request"}
        await self.close(reason)
        return {"ended": True}

    async def close(self, reason: str):
        if self.ending:
            return
        self.ending = True
        self.state.outcome = (
            "do_not_call"
            if self.state.do_not_call
            else ("callback_requested" if self.state.callback else reason)
        )
        farewell = {
            "en": "Thank you for your time. Goodbye.",
            "hi": "आपके समय के लिए धन्यवाद। नमस्ते।",
            "ml": "സമയം നൽകിയതിന് നന്ദി. വിട.",
            "ta": "உங்கள் நேரத்திற்கு நன்றி. வணக்கம்.",
            "mr": "तुमच्या वेळेबद्दल धन्यवाद. नमस्कार.",
        }[self.state.language]
        self.closing_text = farewell
        if reason != "stop_requested":
            await self.session.say(farewell, allow_interruptions=False)
        self.audit(reason)
        if self.job and self.job.room.isconnected():
            await self.job.api.room.delete_room(
                api.DeleteRoomRequest(room=self.job.room.name)
            )
        else:
            self.session.shutdown()


server = AgentServer(session_end_timeout=300)


def log_session_report(report: dict, report_id: str):
    payload = json.dumps(report, ensure_ascii=False, default=str)
    if len(json.dumps({"message": "LEADFLOW_SESSION_REPORT " + payload})) < 48000:
        logger.info("LEADFLOW_SESSION_REPORT %s", payload)
        return
    # The CLI's Go scanner rejects lines above 64 KiB. Keep report data intact
    # while allowing for UTF-8 and the JSON logger's additional escaping.
    pieces = [payload[i : i + 3000] for i in range(0, len(payload), 3000)]
    for index, piece in enumerate(pieces):
        logger.info(
            "LEADFLOW_SESSION_REPORT_CHUNK %s",
            json.dumps(
                {
                    "report_id": report_id,
                    "index": index,
                    "total": len(pieces),
                    "payload": piece,
                },
                ensure_ascii=False,
            ),
        )


async def on_session_end(ctx: JobContext):
    try:
        report = ctx.make_session_report()
    except RuntimeError:
        logger.warning("No session report available because session did not start")
        return
    log_session_report(report.to_dict(), ctx.job.id)


def can_check_silence(session: AgentSession, agent: LeadFlowAgent) -> bool:
    speech = session.current_speech
    return (
        agent.greeting_started
        and not agent.ending
        and session.user_state == "away"
        and session.agent_state == "listening"
        and (speech is None or speech.done())
    )


@server.rtc_session(agent_name="leadflow-test-india", on_session_end=on_session_end)
async def entrypoint(ctx: JobContext):
    state = CallState.from_metadata(ctx.job.metadata)
    tts = inference.TTS(
        model=TTS_MODEL,
        voice=VOICE,
        language="en",
        disable_system_default_fallback=True,
        extra_kwargs={"speed": SPEED},
    )
    session = AgentSession(
        llm=inference.RealtimeModel(model=MODEL, modalities=["text"]),
        tts=tts,
        user_away_timeout=None if ctx.simulation_context() else 20.0,
        min_interruption_duration=0.7,
        session_close_transcript_timeout=5.0,
    )
    silence_task: asyncio.Task | None = None
    end_task: asyncio.Task | None = None
    agent = LeadFlowAgent(state, tts, ctx)
    silence_speech = None
    heartbeat_task = None

    async def monitor_pilot_session():
        thinking_since = None
        clock = asyncio.get_running_loop().time
        while ctx.room.isconnected():
            now = clock()
            if session.agent_state == "thinking" and session.user_state != "speaking":
                if thinking_since is None:
                    thinking_since = now
                elif now - thinking_since >= 120:
                    state.outcome = "agent_processing_stalled"
                    await ctx.api.room.delete_room(
                        api.DeleteRoomRequest(room=ctx.room.name)
                    )
                    session.shutdown()
                    return
            else:
                thinking_since = None
            await ctx.room.local_participant.set_attributes(
                {
                    "leadflow.heartbeat": str(now),
                    "leadflow.session_id": ctx.job.id,
                }
            )
            await asyncio.sleep(10)

    def cancel_silence():
        nonlocal silence_task, silence_speech
        if silence_speech is not None and not silence_speech.done():
            silence_speech.interrupt(force=True)
        silence_speech = None
        if silence_task:
            silence_task.cancel()
            silence_task = None

    @session.on("conversation_item_added")
    def on_conversation_item(event):
        nonlocal end_task
        if getattr(event.item, "role", None) != "user":
            return
        cancel_silence()
        if explicit_opt_out(event.item.text_content or "") and not state.do_not_call:
            agent.mark_opt_out()
            session.interrupt(force=True)
            end_task = asyncio.create_task(agent.close("stop_requested"))

    async def check_silence():
        nonlocal silence_task, silence_speech
        try:
            for index in (0, 2):
                if not can_check_silence(session, agent):
                    return
                silence_speech = session.say(
                    SILENCE_MESSAGES[state.language][index], allow_interruptions=True
                )
                await silence_speech
                if silence_speech.interrupted or session.user_state != "away":
                    return
                silence_speech = None
                if index == 0:
                    await asyncio.sleep(5)
            state.outcome = "no_response"
            if ctx.room.isconnected():
                await ctx.api.room.delete_room(
                    api.DeleteRoomRequest(room=ctx.room.name)
                )
            session.shutdown()
        except asyncio.CancelledError:
            pass
        finally:
            if silence_task is asyncio.current_task():
                silence_task = None
                silence_speech = None

    @session.on("user_state_changed")
    def on_user_state(event: UserStateChangedEvent):
        nonlocal silence_task
        if event.new_state == "speaking":
            cancel_silence()
            return
        if not agent.greeting_started or agent.ending:
            return
        if event.new_state == "away" and silence_task is None:
            silence_task = asyncio.create_task(check_silence())

    async def cleanup():
        cancel_silence()
        if heartbeat_task is not None and heartbeat_task is not asyncio.current_task():
            heartbeat_task.cancel()
            await asyncio.gather(heartbeat_task, return_exceptions=True)
        if state.outcome == "in_progress":
            state.outcome = "session_ended_without_callback"
        logger.info(
            "LEADFLOW_FINAL_OUTCOME %s", json.dumps(asdict(state), ensure_ascii=False)
        )

    ctx.add_shutdown_callback(cleanup)
    await session.start(
        agent=agent,
        room=ctx.room,
        record={"audio": True, "transcript": True, "traces": True, "logs": True},
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(
                noise_cancellation=ai_coustics.audio_enhancement(
                    model=ai_coustics.EnhancerModel.QUAIL_VF_S
                ),
            )
        ),
    )
    if ctx.room.name.startswith("leadflow-pilot-"):
        heartbeat_task = asyncio.create_task(monitor_pilot_session())


if __name__ == "__main__":
    cli.run_app(server)
