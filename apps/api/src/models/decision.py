from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base


class DecisionCase(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("callsession.id", ondelete="CASCADE"), index=True)
    user_turn_id: Mapped[int] = mapped_column(ForeignKey("callturn.id", ondelete="CASCADE"), index=True)
    response_turn_id: Mapped[int | None] = mapped_column(ForeignKey("callturn.id", ondelete="SET NULL"), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(64), default="rtc_live_session")
    topic: Mapped[str] = mapped_column(String(64), default="general")
    prompt: Mapped[str] = mapped_column(Text)
    response: Mapped[str] = mapped_column(Text, default="")
    expected_response: Mapped[str] = mapped_column(Text, default="")
    decision: Mapped[str] = mapped_column(String(32), index=True)
    approved: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    label: Mapped[list[str]] = mapped_column(JSON, default=list)
    reviewer: Mapped[str] = mapped_column(String(128), default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    session: Mapped["CallSession"] = relationship(back_populates="decision_cases")
    user_turn: Mapped["CallTurn"] = relationship(
        foreign_keys=[user_turn_id],
        back_populates="decision_cases_as_user",
    )
    response_turn: Mapped["CallTurn | None"] = relationship(
        foreign_keys=[response_turn_id],
        back_populates="decision_cases_as_response",
    )
    assessments: Mapped[list["DecisionAssessment"]] = relationship(
        back_populates="decision_case",
        cascade="all, delete-orphan",
    )
    export_items: Mapped[list["ExportBatchItem"]] = relationship(
        back_populates="decision_case",
        cascade="all, delete-orphan",
    )


class DecisionAssessment(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("decisioncase.id", ondelete="CASCADE"), index=True)
    decision: Mapped[str] = mapped_column(String(32), index=True)
    summary_reason: Mapped[str] = mapped_column(Text, default="")
    quality_risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    policy_risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    uncertainty_risk: Mapped[str | None] = mapped_column(String(16), nullable=True)
    risk_labels: Mapped[list[str]] = mapped_column(JSON, default=list)
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    decision_case: Mapped["DecisionCase"] = relationship(back_populates="assessments")


class ExportBatch(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    format: Mapped[str] = mapped_column(String(32), index=True, default="sft")
    status: Mapped[str] = mapped_column(String(16), index=True, default="completed")
    created_by: Mapped[str] = mapped_column(String(128), default="")
    filters_json: Mapped[dict] = mapped_column("filters", JSON, default=dict)
    record_count: Mapped[int] = mapped_column(Integer, default=0)
    payload_json: Mapped[list[dict]] = mapped_column("payload", JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list["ExportBatchItem"]] = relationship(
        back_populates="export_batch",
        cascade="all, delete-orphan",
    )


class ExportBatchItem(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    export_batch_id: Mapped[int] = mapped_column(ForeignKey("exportbatch.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("decisioncase.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    export_batch: Mapped["ExportBatch"] = relationship(back_populates="items")
    decision_case: Mapped["DecisionCase"] = relationship(back_populates="export_items")


class EvaluationRun(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(32), index=True, default="replay")
    created_by: Mapped[str] = mapped_column(String(128), default="")
    filters_json: Mapped[dict] = mapped_column("filters", JSON, default=dict)
    case_count: Mapped[int] = mapped_column(Integer, default=0)
    match_count: Mapped[int] = mapped_column(Integer, default=0)
    accuracy: Mapped[float] = mapped_column(default=0.0)
    summary_json: Mapped[dict] = mapped_column("summary", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list["EvaluationRunItem"]] = relationship(
        back_populates="evaluation_run",
        cascade="all, delete-orphan",
    )


class EvaluationRunItem(Base):
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_run_id: Mapped[int] = mapped_column(ForeignKey("evaluationrun.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("decisioncase.id", ondelete="CASCADE"), index=True)
    expected_decision: Mapped[str] = mapped_column(String(32))
    predicted_decision: Mapped[str] = mapped_column(String(32))
    expected_topic: Mapped[str] = mapped_column(String(64), default="general")
    predicted_topic: Mapped[str] = mapped_column(String(64), default="general")
    matched: Mapped[bool] = mapped_column(default=False)
    details_json: Mapped[dict] = mapped_column("details", JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    evaluation_run: Mapped["EvaluationRun"] = relationship(back_populates="items")
