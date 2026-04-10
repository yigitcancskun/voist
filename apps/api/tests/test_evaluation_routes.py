from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.api.routes import create_replay_evaluation, list_evaluation_runs
from src.core.container import ServiceContainer
from src.db.base import Base
from src.models.call import CallSession, CallTurn
from src.models.decision import DecisionAssessment, DecisionCase
from src.models.enums import TurnRole
from src.schemas.session import ReplayEvaluationCreateBody
from src.services.handoff import HandoffService


@pytest.mark.asyncio
async def test_create_replay_evaluation_builds_run_items(tmp_path):
    database_path = tmp_path / "evaluation-routes.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        session = CallSession(id="session-eval")
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content="Beni hemen müşteri temsilcisine bağla",
            route="stt",
            created_at=datetime.now(UTC),
        )
        response_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.HANDOFF,
            content="Sizi canlı temsilciye aktarıyorum.",
            route="handoff",
            created_at=datetime.now(UTC),
        )
        db.add_all([session, user_turn, response_turn])
        await db.flush()

        case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="general",
            prompt=user_turn.content,
            response=response_turn.content,
            expected_response=response_turn.content,
            decision="handoff",
            approved="approved",
            label=["policy_risk"],
            metadata_json={},
        )
        db.add(case)
        await db.flush()
        db.add(
            DecisionAssessment(
                case_id=case.id,
                decision="handoff",
                summary_reason="Customer requested human escalation.",
                quality_risk="low",
                policy_risk="high",
                uncertainty_risk="low",
                risk_labels=["policy_risk"],
                raw_payload={
                    "manual_quality_score": 1,
                    "manual_policy_score": 3,
                    "manual_uncertainty_score": 2,
                },
            )
        )
        await db.commit()

        container = SimpleNamespace(handoff_service=HandoffService())

        run = await create_replay_evaluation(
            body=ReplayEvaluationCreateBody(created_by="phase-5-test", approved="approved", limit=20),
            container=container,  # type: ignore[arg-type]
            db=db,
        )
        assert run.case_count == 1
        assert run.match_count == 1
        assert run.accuracy == 1.0
        assert run.summary_json["routing_accuracy"] == 1.0
        assert run.summary_json["answer_quality_avg"] == 1.0
        assert run.summary_json["risk_score_accuracy"] == 1.0
        assert len(run.items) == 1
        assert run.items[0].expected_decision == "handoff"
        assert run.items[0].predicted_decision == "handoff"
        assert run.items[0].details_json["answer_quality_label"] == "high"

        runs = await list_evaluation_runs(limit=10, db=db)
        assert len(runs) == 1
        assert runs[0].id == run.id

    await engine.dispose()
