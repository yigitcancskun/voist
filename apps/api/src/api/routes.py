from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.deps import get_container, get_db
from src.api.live_events import broadcast_event
from src.core.container import ServiceContainer
from src.models.audio import AudioAsset
from src.models.call import CallSession, CallTurn
from src.models.decision import DecisionAssessment, DecisionCase, EvaluationRun, ExportBatch
from src.models.enums import TurnRole
from src.schemas.session import (
    DecisionCaseCreateBody,
    DecisionCaseRead,
    DecisionCaseUpdateBody,
    EvaluationRunRead,
    ExportBatchRead,
    ReplayEvaluationCreateBody,
    RTCIceCandidateBody,
    RTCSessionDescriptionBody,
    SFTExportCreateBody,
    SessionDetail,
    SessionSummary,
)
from src.services.evaluator import EvaluationService
from src.services.exporter import ExportService

router = APIRouter(prefix="/api")
export_service = ExportService()


@router.get("/sessions", response_model=list[SessionSummary])
async def recent_sessions(
    limit: int = 25,
    db: AsyncSession = Depends(get_db),
) -> list[SessionSummary]:
    result = await db.execute(
        select(CallSession)
        .order_by(CallSession.started_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return [SessionSummary.model_validate(row) for row in result.scalars().all()]


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def session_detail(session_id: str, db: AsyncSession = Depends(get_db)) -> SessionDetail:
    session = await db.scalar(
        select(CallSession)
        .options(
            selectinload(CallSession.turns),
            selectinload(CallSession.audio_assets),
            selectinload(CallSession.decision_cases).selectinload(DecisionCase.assessments),
        )
        .where(CallSession.id == session_id)
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionDetail(
        session=SessionSummary.model_validate(session),
        turns=session.turns,
        audio_assets=session.audio_assets,
        decision_cases=session.decision_cases,
    )


@router.get("/review-cases", response_model=list[DecisionCaseRead])
async def list_review_cases(
    limit: int = 50,
    approved: str | None = None,
    decision: str | None = None,
    session_id: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[DecisionCaseRead]:
    query = (
        select(DecisionCase)
        .options(selectinload(DecisionCase.assessments))
        .order_by(DecisionCase.created_at.desc())
        .limit(max(1, min(limit, 200)))
    )
    if approved:
        query = query.where(DecisionCase.approved == approved)
    if decision:
        query = query.where(DecisionCase.decision == decision)
    if session_id:
        query = query.where(DecisionCase.session_id == session_id)
    result = await db.execute(query)
    return [DecisionCaseRead.model_validate(row) for row in result.scalars().all()]


@router.post("/review-cases", response_model=DecisionCaseRead)
async def create_review_case(
    body: DecisionCaseCreateBody,
    db: AsyncSession = Depends(get_db),
) -> DecisionCaseRead:
    session = await db.get(CallSession, body.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    user_turn = await _find_or_create_turn(
        db,
        session_id=body.session_id,
        role=TurnRole.USER,
        content=body.prompt,
        route="rtc_review_capture",
    )
    response_role = TurnRole.HANDOFF if body.decision == "handoff" else TurnRole.ASSISTANT
    response_route = "handoff" if body.decision == "handoff" else "main"
    response_turn = await _find_or_create_turn(
        db,
        session_id=body.session_id,
        role=response_role,
        content=body.response,
        route=response_route,
    )

    case = DecisionCase(
        session_id=body.session_id,
        user_turn_id=user_turn.id,
        response_turn_id=response_turn.id,
        source="rtc_live_chat_review",
        topic=body.topic,
        prompt=body.prompt,
        response=body.response,
        expected_response=body.expected_response,
        decision=body.decision,
        approved=body.approved,
        label=body.label,
        reviewer=body.reviewer,
        notes=body.notes,
        metadata_json={
            "route": response_route,
            "captured_from": "rtc_live_chat",
        },
    )
    db.add(case)
    await db.flush()

    raw_payload: dict[str, object] = {
        "topic": body.topic,
        "manual_quality_score": body.manual_quality_score,
        "manual_policy_score": body.manual_policy_score,
        "manual_uncertainty_score": body.manual_uncertainty_score,
    }
    assessment = DecisionAssessment(
        case_id=case.id,
        decision=body.decision,
        summary_reason="Captured from RTC live chat review.",
        quality_risk=_score_to_risk_level(body.manual_quality_score) if body.manual_quality_score is not None else "low",
        policy_risk=_score_to_risk_level(body.manual_policy_score) if body.manual_policy_score is not None else "low",
        uncertainty_risk=_score_to_risk_level(body.manual_uncertainty_score) if body.manual_uncertainty_score is not None else "low",
        risk_labels=body.label,
        raw_payload={key: value for key, value in raw_payload.items() if value is not None},
    )
    db.add(assessment)
    await db.commit()

    refreshed_case = await db.scalar(
        select(DecisionCase)
        .options(selectinload(DecisionCase.assessments))
        .where(DecisionCase.id == case.id)
    )
    assert refreshed_case is not None
    return DecisionCaseRead.model_validate(refreshed_case)


@router.patch("/review-cases/{case_id}", response_model=DecisionCaseRead)
async def update_review_case(
    case_id: int,
    body: DecisionCaseUpdateBody,
    db: AsyncSession = Depends(get_db),
) -> DecisionCaseRead:
    case = await db.scalar(
        select(DecisionCase)
        .options(selectinload(DecisionCase.assessments))
        .where(DecisionCase.id == case_id)
    )
    if not case:
        raise HTTPException(status_code=404, detail="Decision case not found")

    payload = body.model_dump(exclude_unset=True)
    manual_scores = {
        "manual_quality_score": payload.pop("manual_quality_score", None),
        "manual_policy_score": payload.pop("manual_policy_score", None),
        "manual_uncertainty_score": payload.pop("manual_uncertainty_score", None),
    }
    for field, value in payload.items():
        setattr(case, field, value)
    if any(score is not None for score in manual_scores.values()):
        assessment = _latest_assessment(case.assessments)
        if assessment is None:
            assessment = DecisionAssessment(
                case_id=case.id,
                decision=case.decision,
                summary_reason="Manual review risk scoring added.",
                risk_labels=[],
                raw_payload={},
            )
            db.add(assessment)
        raw_payload = dict(assessment.raw_payload or {})
        for key, value in manual_scores.items():
            if value is not None:
                raw_payload[key] = value
        assessment.raw_payload = raw_payload
        if manual_scores["manual_quality_score"] is not None:
            assessment.quality_risk = _score_to_risk_level(manual_scores["manual_quality_score"])
        if manual_scores["manual_policy_score"] is not None:
            assessment.policy_risk = _score_to_risk_level(manual_scores["manual_policy_score"])
        if manual_scores["manual_uncertainty_score"] is not None:
            assessment.uncertainty_risk = _score_to_risk_level(manual_scores["manual_uncertainty_score"])
    await db.commit()
    refreshed_case = await db.scalar(
        select(DecisionCase)
        .options(selectinload(DecisionCase.assessments))
        .where(DecisionCase.id == case_id)
    )
    assert refreshed_case is not None
    return DecisionCaseRead.model_validate(refreshed_case)


def _score_to_risk_level(score: int) -> str:
    return {1: "low", 2: "medium", 3: "high"}[score]


def _latest_assessment(assessments: list[DecisionAssessment]) -> DecisionAssessment | None:
    if not assessments:
        return None
    return max(
        assessments,
        key=lambda item: (
            item.created_at or 0,
            item.id or 0,
        ),
    )


async def _find_or_create_turn(
    db: AsyncSession,
    *,
    session_id: str,
    role: TurnRole,
    content: str,
    route: str | None,
) -> CallTurn:
    existing = await db.scalar(
        select(CallTurn)
        .where(
            CallTurn.session_id == session_id,
            CallTurn.role == role,
            CallTurn.content == content,
        )
        .order_by(CallTurn.id.desc())
        .limit(1)
    )
    if existing is not None:
        return existing

    created = CallTurn(
        session_id=session_id,
        role=role,
        content=content,
        route=route,
    )
    db.add(created)
    await db.flush()
    return created


@router.get("/export-batches", response_model=list[ExportBatchRead])
async def list_export_batches(
    limit: int = 25,
    db: AsyncSession = Depends(get_db),
) -> list[ExportBatchRead]:
    result = await db.execute(
        select(ExportBatch)
        .options(selectinload(ExportBatch.items))
        .order_by(ExportBatch.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return [ExportBatchRead.model_validate(row) for row in result.scalars().all()]


@router.post("/exports/sft", response_model=ExportBatchRead)
async def create_sft_export(
    body: SFTExportCreateBody,
    db: AsyncSession = Depends(get_db),
) -> ExportBatchRead:
    batch = await export_service.create_sft_export(
        db,
        created_by=body.created_by,
        approved_state=body.approved,
        topics=body.topics,
    )
    return ExportBatchRead.model_validate(batch)


@router.get("/evaluations", response_model=list[EvaluationRunRead])
async def list_evaluation_runs(
    limit: int = 25,
    db: AsyncSession = Depends(get_db),
) -> list[EvaluationRunRead]:
    result = await db.execute(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.items))
        .order_by(EvaluationRun.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return [EvaluationRunRead.model_validate(row) for row in result.scalars().all()]


@router.post("/evaluations/replay", response_model=EvaluationRunRead)
async def create_replay_evaluation(
    body: ReplayEvaluationCreateBody,
    container: ServiceContainer = Depends(get_container),
    db: AsyncSession = Depends(get_db),
) -> EvaluationRunRead:
    evaluator = EvaluationService(container.handoff_service)
    run = await evaluator.create_replay_run(
        db,
        created_by=body.created_by,
        approved=body.approved,
        topics=body.topics,
        limit=body.limit,
    )
    refreshed_run = await db.scalar(
        select(EvaluationRun)
        .options(selectinload(EvaluationRun.items))
        .where(EvaluationRun.id == run.id)
    )
    assert refreshed_run is not None
    return EvaluationRunRead.model_validate(refreshed_run)


@router.get("/audio-assets/{asset_id}")
async def audio_asset_file(
    asset_id: int,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> FileResponse:
    asset = await db.get(AudioAsset, asset_id)
    if not asset:
        raise HTTPException(status_code=404, detail="Audio asset not found")
    file_path = Path(container.audio_storage.resolve_path(asset.file_path))
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Audio file missing on disk")
    return FileResponse(path=file_path, media_type=asset.mime_type, filename=file_path.name)


@router.post("/rtc/sessions/{session_id}/offer")
async def rtc_offer(
    session_id: str,
    body: RTCSessionDescriptionBody,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, str]:
    try:
        return await container.rtc_service.create_answer(
            session_id,
            body.sdp,
            body.type,
            broadcast_event,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/rtc/sessions/{session_id}/ice-candidate")
async def rtc_ice_candidate(
    session_id: str,
    body: RTCIceCandidateBody,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, str]:
    await container.rtc_service.add_ice_candidate(session_id, body.model_dump())
    return {"status": "ok"}


@router.delete("/rtc/sessions/{session_id}")
async def rtc_hangup(
    session_id: str,
    container: ServiceContainer = Depends(get_container),
) -> dict[str, str]:
    await container.rtc_service.close_session(session_id)
    return {"status": "ok"}
