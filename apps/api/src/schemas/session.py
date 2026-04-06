from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from src.models.enums import SessionState, TurnRole


class SessionSummary(BaseModel):
    id: str
    state: SessionState
    started_at: datetime

    model_config = {"from_attributes": True}


class TurnRead(BaseModel):
    role: TurnRole
    content: str
    route: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class AudioAssetRead(BaseModel):
    id: int
    turn_id: int | None = None
    kind: str
    storage_backend: str
    file_path: str
    mime_type: str
    audio_format: str
    sample_rate: int | None = None
    duration_ms: int | None = None
    size_bytes: int
    sha256: str
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionDetail(BaseModel):
    session: SessionSummary
    turns: list[TurnRead]
    audio_assets: list[AudioAssetRead] = []


class SessionStartMetadata(BaseModel):
    call_id: str


class SessionStartEvent(BaseModel):
    event: Literal["session.start"]
    metadata: SessionStartMetadata


class AudioChunkBody(BaseModel):
    data: str


class AudioChunkEvent(BaseModel):
    event: Literal["audio.chunk"]
    payload: AudioChunkBody


class PlaybackReferenceBody(BaseModel):
    playback_token: str
    timestamp_ms: int | None = None
    data: str


class PlaybackReferenceEvent(BaseModel):
    event: Literal["playback.reference"]
    payload: PlaybackReferenceBody


class TranscriptBody(BaseModel):
    text: str


class TranscriptPartialEvent(BaseModel):
    event: Literal["transcript.partial"]
    payload: TranscriptBody


class TranscriptFinalEvent(BaseModel):
    event: Literal["transcript.final"]
    payload: TranscriptBody


class SessionEndEvent(BaseModel):
    event: Literal["session.end"]


class PlaybackBody(BaseModel):
    playback_token: str


class PlaybackStartedEvent(BaseModel):
    event: Literal["playback.started"]
    payload: PlaybackBody


class PlaybackFinishedEvent(BaseModel):
    event: Literal["playback.finished"]
    payload: PlaybackBody


class PlaybackInterruptBody(BaseModel):
    playback_token: str | None = None
    transcript_preview: str | None = None


class PlaybackInterruptEvent(BaseModel):
    event: Literal["playback.interrupt"]
    payload: PlaybackInterruptBody


class OutboundEvent(BaseModel):
    type: str
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
