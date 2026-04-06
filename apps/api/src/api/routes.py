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
from src.schemas.session import RTCIceCandidateBody, RTCSessionDescriptionBody, SessionDetail, SessionSummary

router = APIRouter(prefix="/api")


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
        .options(selectinload(CallSession.turns), selectinload(CallSession.audio_assets))
        .where(CallSession.id == session_id)
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return SessionDetail(
        session=SessionSummary.model_validate(session),
        turns=session.turns,
        audio_assets=session.audio_assets,
    )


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
