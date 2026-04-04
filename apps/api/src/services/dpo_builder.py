import json
import logging
from collections.abc import AsyncIterator
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.call import CallSession
from src.models.dataset import DpoCandidate
from src.models.enums import DpoStatus, SessionState, TurnRole
from src.services.turkish_text import normalize_turkish_text

logger = logging.getLogger(__name__)


class DPOBuilderService:
    async def create_candidate(self, db: AsyncSession, session: CallSession, judge_score: int) -> DpoCandidate | None:
        user_turn = next((turn for turn in session.turns if turn.role == TurnRole.USER), None)
        assistant_turn = next(
            (turn for turn in reversed(session.turns) if turn.role in {TurnRole.ASSISTANT, TurnRole.HANDOFF}),
            None,
        )
        if not user_turn or not assistant_turn:
            return None

        if judge_score >= 8 and session.latest_emotion_delta >= 0:
            chosen = normalize_turkish_text(assistant_turn.content)
            rejected = self._synthetic_rejected(user_turn.content)
        else:
            chosen = self._synthetic_chosen(user_turn.content)
            rejected = normalize_turkish_text(assistant_turn.content)

        candidate = DpoCandidate(
            session_id=session.id,
            prompt=normalize_turkish_text(user_turn.content),
            chosen=chosen,
            rejected=rejected,
            record_metadata={
                "emotion_delta": session.latest_emotion_delta,
                "judge_score": judge_score,
                "status": DpoStatus.APPROVAL_PENDING.value,
                "session_state": session.state.value,
            },
            status=DpoStatus.APPROVAL_PENDING,
        )
        db.add(candidate)
        await db.flush()
        logger.info("dpo.candidate.created call_id=%s candidate_id=%s", session.id, candidate.id)
        return candidate

    async def list_pending(self, db: AsyncSession) -> list[DpoCandidate]:
        result = await db.execute(
            select(DpoCandidate)
            .where(DpoCandidate.status == DpoStatus.APPROVAL_PENDING)
            .order_by(DpoCandidate.created_at.desc())
        )
        return list(result.scalars().all())

    async def approve(self, db: AsyncSession, candidate_id: int) -> DpoCandidate | None:
        candidate = await db.get(DpoCandidate, candidate_id)
        if not candidate:
            return None
        candidate.status = DpoStatus.APPROVED
        candidate.approved_at = datetime.utcnow()
        await db.flush()
        return candidate

    async def export_jsonl(
        self,
        db: AsyncSession,
        start_date: datetime | None,
        end_date: datetime | None,
    ) -> AsyncIterator[str]:
        query = (
            select(DpoCandidate)
            .options(selectinload(DpoCandidate.session))
            .where(DpoCandidate.status == DpoStatus.APPROVED)
            .order_by(DpoCandidate.created_at.asc())
        )
        if start_date:
            query = query.where(DpoCandidate.created_at >= start_date)
        if end_date:
            query = query.where(DpoCandidate.created_at <= end_date)

        result = await db.stream_scalars(query)
        async for candidate in result:
            candidate.status = DpoStatus.EXPORTED
            candidate.exported_at = datetime.utcnow()
            yield json.dumps(
                {
                    "prompt": candidate.prompt,
                    "chosen": candidate.chosen,
                    "rejected": candidate.rejected,
                },
                ensure_ascii=False,
            ) + "\n"

    def _synthetic_chosen(self, prompt: str) -> str:
        if "kart" in prompt.lower():
            return "Kartınızı hemen güvenceye aldım. Şimdi kimlik doğrulamasını hızlıca tamamlayalım."
        return "Talebinizi netleştirdim ve gerekli işlemi kısa adımlarla hemen başlatıyorum."

    def _synthetic_rejected(self, prompt: str) -> str:
        return (
            "İşlemi başlatabilmem için önce detaylı prosedürü aktaracağım. "
            "Lütfen tüm adımları sırasıyla bekleyin."
        )
