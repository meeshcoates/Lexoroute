from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException

from app.auth import AuthUser
from app.models.db_models import Story
from app.models.stories import ComicCreate, StoryUpdate
from app.routers import stories


def _auth_user(user_id: uuid.UUID) -> AuthUser:
    return AuthUser(user_id=str(user_id), email="user@example.com", claims={"sub": str(user_id)})


def _story(
    owner_id: uuid.UUID,
    *,
    approved: bool = True,
    is_public: bool = False,
    tier: str = "byo",
    prose: str | None = "A grounded story.",
) -> Story:
    now = datetime.now(UTC)
    return Story(
        id=uuid.uuid4(),
        owner_id=owner_id,
        word="salary",
        lang="en",
        source="combined",
        tier=tier,
        model=None,
        payload=None,
        beats=[],
        prose=prose,
        title="Salary",
        is_public=is_public,
        moderation_status="approved" if approved else "pending",
        created_at=now,
        updated_at=now,
    )


def test_generation_options_force_free_model_and_low_effort(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stories.settings, "story_model_free", "cheap-model")
    monkeypatch.setattr(stories.settings, "story_models", ["cheap-model", "expensive-model"])
    profile = type("ProfileStub", (), {"pref_model": "expensive-model", "pref_effort": "high"})()

    model, effort = stories._resolve_generation_options("free", profile)

    assert model == "cheap-model"
    assert effort == "low"


def test_generation_options_allow_byo_profile_when_allowlisted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stories.settings, "story_model_free", "cheap-model")
    monkeypatch.setattr(stories.settings, "story_models", ["cheap-model", "expensive-model"])
    profile = type("ProfileStub", (), {"pref_model": "expensive-model", "pref_effort": "high"})()

    model, effort = stories._resolve_generation_options("byo", profile)

    assert model == "expensive-model"
    assert effort == "high"


def test_generation_options_reject_byo_model_outside_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(stories.settings, "story_model_free", "cheap-model")
    monkeypatch.setattr(stories.settings, "story_models", ["cheap-model"])
    profile = type("ProfileStub", (), {"pref_model": "not-allowed", "pref_effort": "medium"})()

    with pytest.raises(HTTPException) as exc:
        stories._resolve_generation_options("byo", profile)

    assert exc.value.status_code == 400


class FakeSession:
    def __init__(self, row: Story | None):
        self.row = row
        self.flushed = False
        self.refreshed = False

    async def get(self, _model, _story_id):
        return self.row

    async def flush(self):
        self.flushed = True

    async def refresh(self, _row):
        self.refreshed = True


def _patch_session(monkeypatch: pytest.MonkeyPatch, session: FakeSession) -> None:
    @asynccontextmanager
    async def fake_authenticated_session(_user_id: str, _claims: str):
        yield session

    monkeypatch.setattr(stories, "authenticated_session", fake_authenticated_session)


@pytest.mark.asyncio
async def test_update_story_publishes_approved_owner_story(monkeypatch: pytest.MonkeyPatch) -> None:
    owner_id = uuid.uuid4()
    row = _story(owner_id, approved=True, is_public=False)
    session = FakeSession(row)
    _patch_session(monkeypatch, session)

    async def fake_moderate(_texts: list[str]) -> bool:
        return True

    monkeypatch.setattr(stories, "moderate", fake_moderate)

    result = await stories.update_story(row.id, StoryUpdate(is_public=True), _auth_user(owner_id))

    assert result.is_public is True
    assert row.is_public is True
    assert row.moderation_status == "approved"
    assert session.flushed is True
    assert session.refreshed is True


@pytest.mark.asyncio
async def test_update_story_rejects_publish_when_moderation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    owner_id = uuid.uuid4()
    row = _story(owner_id, approved=False, is_public=False)
    _patch_session(monkeypatch, FakeSession(row))

    async def fake_moderate(_texts: list[str]) -> bool:
        return False

    monkeypatch.setattr(stories, "moderate", fake_moderate)

    with pytest.raises(HTTPException) as exc:
        await stories.update_story(row.id, StoryUpdate(is_public=True), _auth_user(owner_id))

    assert exc.value.status_code == 422
    assert row.is_public is False


@pytest.mark.asyncio
async def test_update_story_rejects_free_tier_unpublish(monkeypatch: pytest.MonkeyPatch) -> None:
    owner_id = uuid.uuid4()
    row = _story(owner_id, approved=True, is_public=True, tier="free")
    _patch_session(monkeypatch, FakeSession(row))

    with pytest.raises(HTTPException) as exc:
        await stories.update_story(row.id, StoryUpdate(is_public=False), _auth_user(owner_id))

    assert exc.value.status_code == 400
    assert row.is_public is True


@pytest.mark.asyncio
async def test_update_story_hides_non_owner_story(monkeypatch: pytest.MonkeyPatch) -> None:
    row = _story(uuid.uuid4(), approved=True, is_public=False)
    _patch_session(monkeypatch, FakeSession(row))

    with pytest.raises(HTTPException) as exc:
        await stories.update_story(row.id, StoryUpdate(is_public=True), _auth_user(uuid.uuid4()))

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_create_comic_requires_byo_key_before_db_access() -> None:
    owner_id = uuid.uuid4()

    with pytest.raises(HTTPException) as exc:
        await stories.create_comic(
            uuid.uuid4(),
            ComicCreate(style="illuminated", panel_count=2),
            _auth_user(owner_id),
            x_openai_key=None,
        )

    assert exc.value.status_code == 402
