"""The speech services. SPEECH_PROVIDER picks one; agents keep the same voice names with either."""

from livekit.plugins import sarvam, smallestai

from .config import settings
from .voices import VOICES

SARVAM_LANGUAGE = {"en": "en-IN", "hi": "hi-IN"}


def build_stt(language: str):
    if settings.speech_provider == "sarvam":
        return sarvam.STT(
            api_key=settings.sarvam_api_key,
            language=SARVAM_LANGUAGE[language],
            # codemix keeps the English words that Hindi speakers mix in
            mode="codemix" if language == "hi" else "transcribe",
        )
    # A little under the 1 s that ends the caller's turn (worker.py), so the words arrive in time and in one piece.
    return smallestai.STT(api_key=settings.smallest_api_key, language=language, endpointing_timeout_ms=800)


def build_tts(language: str, voice: str):
    if settings.speech_provider == "sarvam":
        return sarvam.TTS(
            api_key=settings.sarvam_api_key,
            target_language_code=SARVAM_LANGUAGE[language],
            model="bulbul:v3",
            speaker=VOICES[voice].sarvam,
        )
    return smallestai.TTS(
        api_key=settings.smallest_api_key,
        model="lightning_v3.1_pro",
        voice_id=VOICES[voice].smallest,
        language=language,
    )
