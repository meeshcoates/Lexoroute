from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.routers import tts


class _DummyTTSProvider:
    async def synthesize(self, text: str, *, api_key: str | None = None) -> bytes:
        return b"fake-mp3"


def test_anonymous_tts_does_not_enter_authenticated_quota_branch(monkeypatch) -> None:
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://example")
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr("app.services.tts.get_tts_provider", lambda: _DummyTTSProvider())

    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/api/tts", json={"text": "hello"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.content == b"fake-mp3"


def test_tts_clip_prefers_sentence_boundary(monkeypatch) -> None:
    monkeypatch.setattr(settings, "tts_max_chars", 60)

    clipped = tts._clip_for_tts(
        "This first sentence should remain intact. This second sentence is too long to keep whole."
    )

    assert clipped == "This first sentence should remain intact."
