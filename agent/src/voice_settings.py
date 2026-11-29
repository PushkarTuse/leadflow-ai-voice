"""Provider configuration, kept separate from sales policy and telephony."""

import json
import os
from pathlib import Path

MODEL = os.getenv("LEADFLOW_MODEL", "google/gemini-3.8-live")
TTS_MODEL = os.getenv("LEADFLOW_TTS_MODEL", "cartesia/sonic-3")
VOICE = os.getenv("LEADFLOW_VOICE", "9626c31c-bec5-4cca-baa8-f8ba9e84c8bc")
SPEED = float(os.getenv("LEADFLOW_VOICE_SPEED", "1.0"))
PREFIX_CHARS = 32
OPENING = "Hi, this is Priya, the AI assistant with LeadFlow AI. Is this a good time for a quick chat?"


def opening_cache(root: Path | None = None):
    root = root or Path(__file__).resolve().parents[1] / "assets"
    try:
        data = json.loads((root / "opening.json").read_text(encoding="utf-8"))
        expected = {"text": OPENING, "voice": VOICE, "model": TTS_MODEL, "speed": SPEED}
        if (root / "opening.wav").exists() and all(
            data.get(k) == v for k, v in expected.items()
        ):
            return root / "opening.wav", data["sample_rate"]
    except (OSError, ValueError, KeyError):
        pass
    return None
