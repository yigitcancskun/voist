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
    id: int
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


class DecisionAssessmentRead(BaseModel):
    decision: str
    summary_reason: str
    quality_risk: str | None = None
    policy_risk: str | None = None
    uncertainty_risk: str | None = None
    risk_labels: list[str] = []
    raw_payload: dict[str, Any] = {}
    created_at: datetime

    model_config = {"from_attributes": True}


class DecisionCaseRead(BaseModel):
    id: int
    session_id: str
    user_turn_id: int
    response_turn_id: int | None = None
    source: str
    topic: str
    prompt: str
    response: str
    expected_response: str
    decision: str
    approved: str
    label: list[str] = []
    reviewer: str
    notes: str
    metadata: dict[str, Any] = Field(default_factory=dict, validation_alias="metadata_json")
    created_at: datetime
    updated_at: datetime | None = None
    assessments: list[DecisionAssessmentRead] = []

    model_config = {"from_attributes": True}


class SessionDetail(BaseModel):
    session: SessionSummary
    turns: list[TurnRead]
    audio_assets: list[AudioAssetRead] = []
    decision_cases: list[DecisionCaseRead] = []


class DecisionCaseUpdateBody(BaseModel):
    approved: str | None = None
    label: list[str] | None = None
    expected_response: str | None = None
    response: str | None = None
    reviewer: str | None = None
    notes: str | None = None
    topic: str | None = None
    manual_quality_score: int | None = Field(default=None, ge=1, le=3)
    manual_policy_score: int | None = Field(default=None, ge=1, le=3)
    manual_uncertainty_score: int | None = Field(default=None, ge=1, le=3)


class DecisionCaseCreateBody(BaseModel):
    session_id: str
    prompt: str
    response: str
    expected_response: str = ""
    reviewer: str = ""
    notes: str = ""
    topic: str = "general"
    approved: str = "pending"
    label: list[str] = []
    decision: str = "respond"
    manual_quality_score: int | None = Field(default=None, ge=1, le=3)
    manual_policy_score: int | None = Field(default=None, ge=1, le=3)
    manual_uncertainty_score: int | None = Field(default=None, ge=1, le=3)


class ExportBatchItemRead(BaseModel):
    id: int
    case_id: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ExportBatchRead(BaseModel):
    id: int
    format: str
    status: str
    created_by: str
    filters_json: dict[str, Any] = Field(default_factory=dict, validation_alias="filters_json")
    record_count: int
    payload_json: list[dict[str, Any]] = Field(default_factory=list, validation_alias="payload_json")
    created_at: datetime
    items: list[ExportBatchItemRead] = []

    model_config = {"from_attributes": True}


class SFTExportCreateBody(BaseModel):
    created_by: str = ""
    approved: str = "approved"
    topics: list[str] | None = None


class EvaluationRunItemRead(BaseModel):
    id: int
    case_id: int
    expected_decision: str
    predicted_decision: str
    expected_topic: str
    predicted_topic: str
    matched: bool
    details_json: dict[str, Any] = Field(default_factory=dict, validation_alias="details_json")
    created_at: datetime

    model_config = {"from_attributes": True}


class EvaluationRunRead(BaseModel):
    id: int
    kind: str
    created_by: str
    filters_json: dict[str, Any] = Field(default_factory=dict, validation_alias="filters_json")
    case_count: int
    match_count: int
    accuracy: float
    summary_json: dict[str, Any] = Field(default_factory=dict, validation_alias="summary_json")
    created_at: datetime
    items: list[EvaluationRunItemRead] = []

    model_config = {"from_attributes": True}


class ReplayEvaluationCreateBody(BaseModel):
    created_by: str = ""
    approved: str | None = None
    topics: list[str] | None = None
    limit: int = 50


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


class RTCSessionDescriptionBody(BaseModel):
    sdp: str
    type: str


class RTCIceCandidateBody(BaseModel):
    candidate: str | None = None
    sdpMid: str | None = None
    sdpMLineIndex: int | None = None


class OutboundEvent(BaseModel):
    type: str
    session_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
