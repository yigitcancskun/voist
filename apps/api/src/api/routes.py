from pathlib import Path

from dataclasses import asdict
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.api.deps import get_container, get_db
from src.core.container import ServiceContainer
from src.models.call import CallSession
from src.models.audio import AudioAsset
from src.models.dataset import DpoCandidate
from src.models.enums import SessionState
from src.schemas.dataset import DpoApproveResponse, DpoCandidateRead, DpoCandidateUpdate, ExportParams
from src.schemas.metrics import MetricsStatsResponse
from src.schemas.session import SessionDetail, SessionSummary
from src.schemas.settings import HandoffSettingsPatch, HandoffSettingsRead

router = APIRouter(prefix="/api")


@router.get("/metrics/stats", response_model=MetricsStatsResponse)
async def metrics_stats(
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> MetricsStatsResponse:
    stats = await container.metrics_service.aggregate_stats(db)
    return MetricsStatsResponse(**stats)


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


@router.get("/sessions/live", response_model=list[SessionSummary])
async def live_sessions(db: AsyncSession = Depends(get_db)) -> list[SessionSummary]:
    result = await db.execute(
        select(CallSession)
        .where(CallSession.state == SessionState.LIVE)
        .order_by(CallSession.started_at.desc())
    )
    return [SessionSummary.model_validate(row) for row in result.scalars().all()]


@router.get("/sessions/{session_id}", response_model=SessionDetail)
async def session_detail(session_id: str, db: AsyncSession = Depends(get_db)) -> SessionDetail:
    session = await db.scalar(
        select(CallSession)
        .options(selectinload(CallSession.turns), selectinload(CallSession.audio_assets))
        .where(CallSession.id == session_id)
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionDetail(session=SessionSummary.model_validate(session), turns=session.turns, audio_assets=session.audio_assets)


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


@router.get("/dataset/pending", response_model=list[DpoCandidateRead])
async def pending_candidates(
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> list[DpoCandidateRead]:
    candidates = await container.dpo_builder.list_pending(db)
    return [DpoCandidateRead.model_validate(candidate) for candidate in candidates]


@router.post("/dataset/{candidate_id}/approve", response_model=DpoApproveResponse)
async def approve_candidate(
    candidate_id: int,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> DpoApproveResponse:
    candidate = await container.dpo_builder.approve(db, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")
    operator_label = 0 if bool(candidate.record_metadata.get("operator_edited")) else 1
    await container.metrics_service.record_operator_review(
        db,
        candidate=candidate,
        action="approve",
        operator_label=operator_label,
    )
    await db.commit()
    return DpoApproveResponse(
        candidate_id=candidate.id,
        status=candidate.status,
        approved_at=candidate.approved_at,
    )


@router.patch("/dataset/{candidate_id}", response_model=DpoCandidateRead)
async def update_candidate(
    candidate_id: int,
    payload: DpoCandidateUpdate,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> DpoCandidateRead:
    candidate = await db.get(DpoCandidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    updates = payload.model_dump(exclude_none=True)
    for field_name, value in updates.items():
        setattr(candidate, field_name, value)
    candidate.record_metadata = {
        **candidate.record_metadata,
        "operator_edited": True,
        "operator_review_action": "edit",
    }

    await container.metrics_service.record_operator_review(
        db,
        candidate=candidate,
        action="edit",
        operator_label=0,
    )

    await db.flush()
    await db.commit()
    await db.refresh(candidate)
    return DpoCandidateRead.model_validate(candidate)


@router.delete("/dataset/{candidate_id}", status_code=204)
async def delete_candidate(
    candidate_id: int,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> None:
    candidate = await db.get(DpoCandidate, candidate_id)
    if not candidate:
        raise HTTPException(status_code=404, detail="Candidate not found")

    await container.metrics_service.record_operator_review(
        db,
        candidate=candidate,
        action="delete",
        operator_label=0,
    )
    await db.delete(candidate)
    await db.commit()


@router.get("/stats", response_model=MetricsStatsResponse)
async def stats_alias(
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> MetricsStatsResponse:
    stats = await container.metrics_service.aggregate_stats(db)
    return MetricsStatsResponse(**stats)


@router.get("/dataset/export")
async def export_dataset(
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> StreamingResponse:
    params = ExportParams(start_date=start_date, end_date=end_date)

    async def stream():
        async for line in container.dpo_builder.export_jsonl(db, params.start_date, params.end_date):
            yield line
        await db.commit()

    return StreamingResponse(stream(), media_type="application/jsonl")


@router.get("/settings/handoff", response_model=HandoffSettingsRead)
async def get_handoff_settings(
    container: ServiceContainer = Depends(get_container),
) -> HandoffSettingsRead:
    snapshot = container.settings_cache.get_handoff()
    return HandoffSettingsRead(**asdict(snapshot))


@router.patch("/settings/handoff", response_model=HandoffSettingsRead)
async def patch_handoff_settings(
    payload: HandoffSettingsPatch,
    db: AsyncSession = Depends(get_db),
    container: ServiceContainer = Depends(get_container),
) -> HandoffSettingsRead:
    snapshot = await container.settings_cache.update_handoff(db, payload)
    await db.commit()
    return HandoffSettingsRead(**asdict(snapshot))
