import uuid
from datetime import datetime

from sqlalchemy import JSON, DateTime, Enum, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base
from src.models.enums import EventType, SessionState, TurnRole


class CallSession(Base):
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    state: Mapped[SessionState] = mapped_column(Enum(SessionState), default=SessionState.LIVE)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    emotion_score: Mapped[int] = mapped_column(Integer, default=50)
    latest_emotion_delta: Mapped[int] = mapped_column(Integer, default=0)
    avg_prefix_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    avg_main_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    total_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    consecutive_system_errors: Mapped[int] = mapped_column(Integer, default=0)
    low_confidence_stt_count: Mapped[int] = mapped_column(Integer, default=0)
    handoff_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    turns: Mapped[list["CallTurn"]] = relationship(back_populates="session", cascade="all, delete-orphan")
    emotion_samples: Mapped[list["EmotionSample"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )
    system_events: Mapped[list["SystemEvent"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )
    judge_evaluation: Mapped["JudgeEvaluation | None"] = relationship(
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    dpo_candidate: Mapped["DpoCandidate | None"] = relationship(
        back_populates="session",
        uselist=False,
        cascade="all, delete-orphan",
    )
    audio_assets: Mapped[list["AudioAsset"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
    )


class CallTurn(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("callsession.id", ondelete="CASCADE"), index=True)
    role: Mapped[TurnRole] = mapped_column(Enum(TurnRole))
    content: Mapped[str] = mapped_column(Text)
    stt_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    route: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped["CallSession"] = relationship(back_populates="turns")
    audio_assets: Mapped[list["AudioAsset"]] = relationship(
        back_populates="turn",
        cascade="all, delete-orphan",
    )


class EmotionSample(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("callsession.id", ondelete="CASCADE"), index=True)
    angry_probability: Mapped[float] = mapped_column(Float)
    calm_probability: Mapped[float] = mapped_column(Float)
    emotion_delta: Mapped[int] = mapped_column(Integer)
    session_score: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped["CallSession"] = relationship(back_populates="emotion_samples")


class SystemEvent(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("callsession.id", ondelete="CASCADE"), index=True)
    event_type: Mapped[EventType] = mapped_column(Enum(EventType))
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    session: Mapped["CallSession"] = relationship(back_populates="system_events")
