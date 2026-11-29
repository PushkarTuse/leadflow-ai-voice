import asyncio
import json
import sys
import wave
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import inference
from livekit.agents.utils import http_context

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from voice_settings import OPENING, SPEED, TTS_MODEL, VOICE  # noqa: E402

load_dotenv(ROOT / ".env.local")


async def main():
    async with http_context.open():
        tts = inference.TTS(
            model=TTS_MODEL,
            voice=VOICE,
            language="en",
            extra_kwargs={"speed": SPEED},
            disable_system_default_fallback=True,
        )
        try:
            frames = [e.frame async for e in tts.synthesize(OPENING)]
            with wave.open(str(ROOT / "assets" / "opening.wav"), "wb") as out:
                out.setnchannels(frames[0].num_channels)
                out.setsampwidth(2)
                out.setframerate(frames[0].sample_rate)
                for frame in frames:
                    out.writeframes(bytes(frame.data))
            (ROOT / "assets" / "opening.json").write_text(
                json.dumps(
                    {
                        "text": OPENING,
                        "voice": VOICE,
                        "model": TTS_MODEL,
                        "speed": SPEED,
                        "sample_rate": frames[0].sample_rate,
                    }
                ),
                encoding="utf-8",
            )
        finally:
            await tts.aclose()


asyncio.run(main())
