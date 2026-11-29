import asyncio
import json
import sys
import time
import wave
from pathlib import Path

from dotenv import load_dotenv
from livekit.agents import inference

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from voice_settings import TTS_MODEL, VOICE

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env.local")
SAMPLES = {
    "en": "Hi, this is Priya with LeadFlow AI. We help simplify bookings and everyday business tasks. Would speaking with a founder be useful?",
    "hi": "हम आपके व्यवसाय की वेबसाइट और बुकिंग प्रक्रिया को आसान बनाने में मदद करते हैं। क्या आप हमारे संस्थापक से बात करना चाहेंगे?",
    "hinglish": "हम आपकी website और booking process को आसान बना सकते हैं। क्या founder से एक छोटी call आपके लिए useful होगी?",
    "ml": "നിങ്ങളുടെ ബിസിനസ്സിന്റെ വെബ്സൈറ്റും ബുക്കിംഗ് സംവിധാനവും മെച്ചപ്പെടുത്താൻ ഞങ്ങൾ സഹായിക്കുന്നു. ഞങ്ങളുടെ സ്ഥാപകനുമായി സംസാരിക്കാൻ താൽപ്പര്യമുണ്ടോ?",
    "mr": "आम्ही तुमच्या व्यवसायाची वेबसाइट आणि बुकिंग प्रक्रिया सोपी करण्यास मदत करतो. आमच्या संस्थापकांशी बोलायला आवडेल का?",
    "ta": "உங்கள் வணிகத்தின் இணையதளத்தையும் முன்பதிவு முறையையும் மேம்படுத்த உதவுகிறோம். எங்கள் நிறுவனருடன் பேச விரும்புகிறீர்களா?",
}


async def main(voice=VOICE, prefix=""):
    results = []
    for name, text in SAMPLES.items():
        for speed in [1.0, 0.95] if name == "en" else [1.0]:
            tts = inference.TTS(
                model=TTS_MODEL,
                voice=voice,
                language="hi" if name == "hinglish" else name,
                extra_kwargs={"speed": speed},
                disable_system_default_fallback=True,
            )
            start = time.monotonic()
            first = None
            frames = []
            try:
                async for event in tts.synthesize(text):
                    if first is None:
                        first = time.monotonic() - start
                    frames.append(event.frame)
                path = ROOT / "auditions" / f"{prefix}{name}-{speed}.wav"
                if not frames:
                    raise RuntimeError("No audio generated")
                with wave.open(str(path), "wb") as w:
                    w.setnchannels(frames[0].num_channels)
                    w.setsampwidth(2)
                    w.setframerate(frames[0].sample_rate)
                    for f in frames:
                        w.writeframes(bytes(f.data))
                results.append(
                    {
                        "sample": path.name,
                        "ttfb_seconds": round(first, 3),
                        "duration_seconds": round(
                            sum(f.samples_per_channel / f.sample_rate for f in frames),
                            3,
                        ),
                        "voice": voice,
                        "speed": speed,
                    }
                )
            finally:
                await tts.aclose()
    (ROOT / "auditions" / f"{prefix}measurements.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, indent=2))


async def run():
    from livekit.agents.utils import http_context

    async with http_context.open():
        await main()


if __name__ == "__main__":
    asyncio.run(run())
