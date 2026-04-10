from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.api.routes import create_review_case, list_review_cases, update_review_case
from src.db.base import Base
from src.models.call import CallSession, CallTurn
from src.models.decision import DecisionAssessment, DecisionCase
from src.models.enums import TurnRole
from src.schemas.session import DecisionCaseCreateBody, DecisionCaseUpdateBody


@pytest.mark.asyncio
async def test_review_routes_list_and_update_cases(tmp_path):
    database_path = tmp_path / "review-routes.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        session = CallSession(id="session-1")
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content="Kartımı kaybettim, ne yapmalıyım?",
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
            topic="lost_card",
            prompt=user_turn.content,
            response=response_turn.content,
            decision="handoff",
            approved="pending",
            label=["policy_risk"],
            metadata_json={"route": "handoff"},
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
                raw_payload={"topic": "lost_card"},
            )
        )
        await db.commit()

        listed = await list_review_cases(limit=20, approved="pending", decision="handoff", session_id=None, db=db)
        assert len(listed) == 1
        assert listed[0].session_id == "session-1"
        assert listed[0].topic == "lost_card"

        updated = await update_review_case(
            case_id=case.id,
            body=DecisionCaseUpdateBody(
                approved="approved",
                reviewer="ml-operator",
                notes="Safe to include in training set.",
                expected_response="Önce kartınızı bloke edin, ardından resmi kanaldan yenisini talep edin.",
                label=["approved_for_training", "safe"],
                manual_quality_score=2,
                manual_policy_score=3,
                manual_uncertainty_score=1,
            ),
            db=db,
        )
        assert updated.approved == "approved"
        assert updated.reviewer == "ml-operator"
        assert updated.label == ["approved_for_training", "safe"]
        assert updated.expected_response.startswith("Önce kartınızı bloke edin")
        assert updated.assessments[0].quality_risk == "medium"
        assert updated.assessments[0].policy_risk == "high"
        assert updated.assessments[0].uncertainty_risk == "low"
        assert updated.assessments[0].raw_payload["manual_quality_score"] == 2

        created = await create_review_case(
            body=DecisionCaseCreateBody(
                session_id=session.id,
                prompt="Kartımı kaybettim, ne yapmalıyım?",
                response="Kartınızı hemen uygulamadan kapatın.",
                expected_response="Kartı kapatıp yeni kart başvurusu yönlendirmesi verilmeliydi.",
                reviewer="rtc-operator",
                notes="Live chat uzerinden isaretlendi.",
                topic="lost_card",
                label=["needs_edit"],
                manual_quality_score=3,
                manual_policy_score=2,
                manual_uncertainty_score=1,
            ),
            db=db,
        )
        assert created.source == "rtc_live_chat_review"
        assert created.reviewer == "rtc-operator"
        assert created.expected_response.startswith("Kartı kapatıp")
        assert created.assessments[0].quality_risk == "high"

    await engine.dispose()
