"""TTS provider factory.

To add a new provider:
  1. Create `<name>_tts.py` in this package implementing the TTSProvider protocol.
  2. Add an `elif settings.tts_provider == "<name>":` branch below.
  3. Document the required env vars in `.env.example`.
"""

from app.config import settings
from app.services.tts.base import TTSProvider


def get_tts_provider() -> TTSProvider:
    if settings.tts_provider == "openai":
        from app.services.tts.openai_tts import OpenAITTSProvider

        if not settings.openai_api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is required when TTS_PROVIDER=openai"
            )
        return OpenAITTSProvider(
            api_key=settings.openai_api_key,
            model=settings.tts_model,
            voice=settings.tts_voice,
        )

    # Future providers — uncomment and fill in when adding:
    # elif settings.tts_provider == "elevenlabs":
    #     from app.services.tts.elevenlabs_tts import ElevenLabsTTSProvider
    #     if not settings.elevenlabs_api_key:
    #         raise RuntimeError("ELEVENLABS_API_KEY is required when TTS_PROVIDER=elevenlabs")
    #     return ElevenLabsTTSProvider(api_key=settings.elevenlabs_api_key, voice_id=settings.tts_voice)

    raise ValueError(
        f"Unknown TTS_PROVIDER={settings.tts_provider!r}. "
        "Supported: 'openai'. See services/tts/__init__.py to add more."
    )


__all__ = ["TTSProvider", "get_tts_provider"]
