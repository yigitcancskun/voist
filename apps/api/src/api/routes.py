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
from src.models.call import CallSession
from src.models.decision import DecisionCase, EvaluationRun, ExportBatch
from src.schemas.session import (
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
    for field, value in payload.items():
        setattr(case, field, value)
    await db.commit()
    refreshed_case = await db.scalar(
        select(DecisionCase)
        .options(selectinload(DecisionCase.assessments))
        .where(DecisionCase.id == case_id)
    )
    assert refreshed_case is not None
    return DecisionCaseRead.model_validate(refreshed_case)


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
