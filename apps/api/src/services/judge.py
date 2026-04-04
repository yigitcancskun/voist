import logging
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.call import CallSession
from src.models.evaluation import JudgeEvaluation
from src.models.enums import SessionState, TurnRole
from src.services.llm import LLMService
from src.services.metrics import MetricsService

logger = logging.getLogger(__name__)


class JudgeService:
    def __init__(self, llm_service: LLMService, metrics_service: MetricsService) -> None:
        self.llm_service = llm_service
        self.metrics_service = metrics_service

    async def evaluate_session(self, db: AsyncSession, session: CallSession) -> JudgeEvaluation | None:
        user_turn = next((turn for turn in session.turns if turn.role == TurnRole.USER), None)
        assistant_turn = next(
            (turn for turn in reversed(session.turns) if turn.role in {TurnRole.ASSISTANT, TurnRole.HANDOFF}),
            None,
        )
        if not user_turn or not assistant_turn:
            return None

        score, rationale = await self.llm_service.score_transcript(user_turn.content, assistant_turn.content)
        logger.info("judge.score call_id=%s score=%s", session.id, score)

        evaluation = JudgeEvaluation(
            session_id=session.id,
            score=score,
            rationale=rationale,
            balanced_accuracy=None,
            variance_summary=None,
        )
        db.add(evaluation)
        session.state = SessionState.JUDGING
        await db.flush()
        return evaluation
