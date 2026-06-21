from typing import Protocol, runtime_checkable


@runtime_checkable
class TTSProvider(Protocol):
    """Text-to-speech provider protocol.

    Implement this to add a new provider (e.g. ElevenLabs, Azure, Cartesia).
    Register it in `get_tts_provider()` in `__init__.py`.
    """

    @property
    def provider_id(self) -> str:
        """Stable identifier for this provider, e.g. 'openai', 'elevenlabs'."""
        ...

    async def synthesize(self, text: str, *, api_key: str | None = None) -> bytes:
        """Return MP3 bytes for *text*.

        If *api_key* is given (BYO key from the request header) it overrides the
        server-configured key — useful when a user brings their own account.
        """
        ...
