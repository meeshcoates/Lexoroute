import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Profile
# ---------------------------------------------------------------------------

class ProfileResponse(BaseModel):
    user_id: uuid.UUID
    display_name: str | None
    pref_model: str | None
    pref_effort: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=100)
    pref_model: str | None = Field(default=None, max_length=100)
    pref_effort: str | None = Field(default=None, max_length=20)


class StoryOptionsResponse(BaseModel):
    story_model_free: str
    story_models: list[str]
    effort_levels: list[str]


# ---------------------------------------------------------------------------
# Stories
# ---------------------------------------------------------------------------

class StoryPublic(BaseModel):
    """Columns safe for public (anonymous) consumption — mirrors app_public grants."""
    id: uuid.UUID
    word: str
    lang: str
    source: str
    title: str | None
    beats: list[Any] | None
    prose: str | None
    created_at: datetime
    star_count: int = 0
    user_has_starred: bool = False

    model_config = {"from_attributes": True}


class StoryOwner(StoryPublic):
    """Full story row visible to the authenticated owner."""
    owner_id: uuid.UUID
    tier: str
    model: str | None
    sense: str | None
    is_public: bool
    moderation_status: str
    updated_at: datetime


class StoryListItem(BaseModel):
    id: uuid.UUID
    word: str
    lang: str
    source: str
    tier: str
    title: str | None
    is_public: bool
    moderation_status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class StoryCreate(BaseModel):
    word: str = Field(..., min_length=1, max_length=100)
    lang: str = Field(default="en", min_length=2, max_length=10)
    source: Literal["combined", "wikidata", "wiktionary", "wiktextract"] = "combined"
    sense: str | None = Field(default=None, max_length=20)
    tone_note: str | None = Field(default=None, max_length=500)  # BYO only
    publish: bool = False                                          # BYO only


class StoryUpdate(BaseModel):
    is_public: bool


# ---------------------------------------------------------------------------
# Comics
# ---------------------------------------------------------------------------

class ComicCreate(BaseModel):
    style: str = Field(default="illuminated", pattern="^(illuminated|noir|woodcut|ligne_claire)$")
    panel_count: int = Field(default=4, ge=2, le=8)
    text_model: str | None = Field(default=None, max_length=100)
    image_model: str | None = Field(default=None, max_length=100)


class ComicPanelResponse(BaseModel):
    panel_id: str
    beat_step_ids: list[str]
    caption: str
    narration: str | None = None
    image_prompt: str
    image_data_url: str | None = None
    citation_refs: list[dict[str, Any]]
    safety_status: str


class ComicBookResponse(BaseModel):
    id: uuid.UUID
    story_id: uuid.UUID
    owner_id: uuid.UUID
    tier: str
    model_text: str
    model_image: str
    style: str
    status: str
    panels: list[ComicPanelResponse]
    coverage: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Feedback
# ---------------------------------------------------------------------------

class FeedbackCreate(BaseModel):
    kind: str = Field(..., pattern="^(wrong_etymology|wrong_story|other)$")
    note: str | None = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    id: uuid.UUID
    story_id: uuid.UUID
    user_id: uuid.UUID
    kind: str
    note: str | None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
