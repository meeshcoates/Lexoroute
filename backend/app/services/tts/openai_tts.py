from openai import AsyncOpenAI


class OpenAITTSProvider:
    provider_id = "openai"

    def __init__(self, api_key: str, model: str = "tts-1", voice: str = "nova") -> None:
        self._api_key = api_key
        self._model = model
        self._voice = voice

    async def synthesize(self, text: str, *, api_key: str | None = None) -> bytes:
        client = AsyncOpenAI(api_key=api_key or self._api_key)
        response = await client.audio.speech.create(
            model=self._model,
            voice=self._voice,  # type: ignore[arg-type]
            input=text,
            response_format="mp3",
        )
        return response.content
