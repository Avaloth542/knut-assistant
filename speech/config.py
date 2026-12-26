"""Settings, read from .env in the project folder."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"

# The simpler Piper voices, one per language: for languages the natural voice does not know, or with VOICE=piper. They are downloaded the first time they are needed.
VOICES = {
    "en": "en_US-lessac-medium",
    "de": "de_DE-thorsten-medium",
    "fr": "fr_FR-siwis-medium",
    "es": "es_ES-davefx-medium",
    "it": "it_IT-paola-medium",
    "pt": "pt_BR-faber-medium",
    "nl": "nl_NL-mls-medium",
    "pl": "pl_PL-gosia-medium",
    "tr": "tr_TR-dfki-medium",
    "hi": "hi_IN-priyamvada-medium",
    "ru": "ru_RU-irina-medium",
    "uk": "uk_UA-ukrainian_tts-medium",
    "zh": "zh_CN-huayan-medium",
    "ar": "ar_JO-kareem-medium",
}


@dataclass
class Config:
    languages: list[str] = field(default_factory=lambda: ["en", "de"])
    whisper_model: str = "auto"  # the large one with an NVIDIA card, else the small one
    whisper_device: str = "auto"
    hotwords: str = ""
    voice: str = "M5"


def load() -> Config:
    load_dotenv(ROOT / ".env")
    env = lambda k, d="": (os.environ.get(k) or d).strip()
    langs = [x.strip().lower() for x in env("LANGUAGES", "en,de").split(",") if x.strip()]
    unknown = [x for x in langs if x not in VOICES]
    if unknown:
        raise SystemExit(f"No voice for: {', '.join(unknown)}. Available: {', '.join(VOICES)}")
    return Config(
        languages=langs,
        whisper_model=env("WHISPER_MODEL", "auto").lower(),
        whisper_device=env("WHISPER_DEVICE", "auto"),
        hotwords=env("HOTWORDS", "Hey Knut"),
        voice=env("VOICE", "M5"),
    )
