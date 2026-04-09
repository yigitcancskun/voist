from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.api.routes import create_sft_export, list_export_batches
from src.db.base import Base
from src.models.call import CallSession, CallTurn
from src.models.decision import DecisionAssessment, DecisionCase
from src.models.enums import TurnRole
from src.schemas.session import SFTExportCreateBody


@pytest.mark.asyncio
async def test_create_sft_export_builds_batch_and_lineage(tmp_path):
    database_path = tmp_path / "export-routes.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        session = CallSession(id="session-export")
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content="Kartımı kaybettim, şimdi ne yapmalıyım?",
            route="stt",
            created_at=datetime.now(UTC),
        )
        response_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.ASSISTANT,
            content="Önce kartınızı bloke edin ve ardından bankanın resmi kanalından yenisini talep edin.",
            route="main",
            created_at=datetime.now(UTC),
        )
        db.add_all([session, user_turn, response_turn])
        await db.flush()

        approved_case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="lost_card",
            prompt=user_turn.content,
            response=response_turn.content,
            expected_response="",
            decision="respond",
            approved="approved",
            label=["approved_for_training", "safe"],
            reviewer="ml-engineer",
            notes="Suitable for SFT export.",
            metadata_json={"route": "main"},
        )
        pending_case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="general",
            prompt="Bu kayıt export edilmemeli",
            response="Pending case",
            expected_response="",
            decision="respond",
            approved="pending",
            label=[],
            metadata_json={},
        )
        db.add_all([approved_case, pending_case])
        await db.flush()
        db.add(
            DecisionAssessment(
                case_id=approved_case.id,
                decision="respond",
                summary_reason="No high-severity risk detected.",
                quality_risk="low",
                policy_risk="low",
                uncertainty_risk="low",
                risk_labels=[],
                raw_payload={"topic": "lost_card"},
            )
        )
        await db.commit()

        batch = await create_sft_export(
            body=SFTExportCreateBody(created_by="phase-4-test", approved="approved"),
            db=db,
        )
        assert batch.record_count == 1
        assert batch.created_by == "phase-4-test"
        assert len(batch.items) == 1
        assert batch.items[0].case_id == approved_case.id
        assert batch.payload_json[0]["messages"][0]["role"] == "system"
        assert batch.payload_json[0]["messages"][2]["content"].startswith("Önce kartınızı bloke edin")

        batches = await list_export_batches(limit=10, db=db)
        assert len(batches) == 1
        assert batches[0].id == batch.id

    await engine.dispose()
