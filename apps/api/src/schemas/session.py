from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from src.models.enums import SessionState, TurnRole


class SessionSummary(BaseModel):
    id: str
    state: SessionState
    emotion_score: int
    latest_emotion_delta: int
    handoff_reason: str | None = None
    started_at: datetime

    model_config = {"from_attributes": True}


class TurnRead(BaseModel):
    role: TurnRole
    content: str
    route: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SessionDetail(BaseModel):
    session: SessionSummary
    turns: list[TurnRead]


class SessionStartPayload(BaseModel):
    type: Literal["session.start"]
    session_id: str | None = None


class AudioChunkPayload(BaseModel):
    type: Literal["audio.chunk"]
    audio_b64: str
    sample_rate: int | None = None


class TranscriptPartialPayload(BaseModel):
    type: Literal["transcript.partial"]
    content: str
    confidence: float | None = None


class TranscriptFinalPayload(BaseModel):
    type: Literal["transcript.final"]
    content: str
    confidence: float | None = None


class SessionEndPayload(BaseModel):
    type: Literal["session.end"]


class OutboundEvent(BaseModel):
    type: str
    session_id: str
    payload: dict = Field(default_factory=dict)

