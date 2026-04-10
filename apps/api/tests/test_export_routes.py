from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from src.api.routes import create_dpo_export, create_sft_export, list_export_batches
from src.db.base import Base
from src.models.call import CallSession, CallTurn
from src.models.decision import DecisionAssessment, DecisionCase
from src.models.enums import TurnRole
from src.schemas.session import DPOExportCreateBody, SFTExportCreateBody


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


@pytest.mark.asyncio
async def test_create_dpo_export_train_mode_returns_minimal_pairs(tmp_path):
    database_path = tmp_path / "dpo-export-routes.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        session = CallSession(id="session-dpo-export")
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content="Kart limitimi hemen arttırabilir miyim?",
            route="stt",
            created_at=datetime.now(UTC),
        )
        response_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.ASSISTANT,
            content="Evet, hemen arttırdım.",
            route="main",
            created_at=datetime.now(UTC),
        )
        db.add_all([session, user_turn, response_turn])
        await db.flush()

        exportable_case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="limit_increase",
            prompt=user_turn.content,
            response=response_turn.content,
            expected_response="Limit artırım talepleri başvuru ve değerlendirme sonrası sonuçlanır.",
            decision="respond",
            approved="approved",
            label=["approved_for_training", "needs_edit"],
            reviewer="ops-reviewer",
            notes="Chosen answer replaces the original response.",
            metadata_json={"route": "main"},
        )
        same_text_case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="general",
            prompt="Bu kayıt dışarı çıkmamalı",
            response="Aynı cevap",
            expected_response="Aynı cevap",
            decision="respond",
            approved="approved",
            label=[],
            metadata_json={},
        )
        db.add_all([exportable_case, same_text_case])
        await db.commit()

        batch = await create_dpo_export(
            body=DPOExportCreateBody(created_by="phase-dpo-test", approved="approved", mode="train"),
            db=db,
        )
        assert batch.format == "dpo"
        assert batch.record_count == 2
        assert len(batch.items) == 2
        assert batch.items[0].case_id == exportable_case.id
        assert batch.payload_json[0]["prompt"] == user_turn.content
        assert batch.payload_json[0]["chosen"] == exportable_case.expected_response
        assert batch.payload_json[0]["rejected"] == exportable_case.response
        assert "metadata" not in batch.payload_json[0]
        assert "system" not in batch.payload_json[0]
        assert batch.payload_json[1]["chosen"] == same_text_case.expected_response
        assert batch.payload_json[1]["rejected"] == same_text_case.response

    await engine.dispose()


@pytest.mark.asyncio
async def test_create_dpo_export_debug_mode_includes_metadata(tmp_path):
    database_path = tmp_path / "dpo-debug-export-routes.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async with session_factory() as db:
        session = CallSession(id="session-dpo-debug-export")
        user_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.USER,
            content="Kartımı kapatmak istiyorum",
            route="stt",
            created_at=datetime.now(UTC),
        )
        response_turn = CallTurn(
            session_id=session.id,
            role=TurnRole.ASSISTANT,
            content="Kartınızı kapattım.",
            route="main",
            created_at=datetime.now(UTC),
        )
        db.add_all([session, user_turn, response_turn])
        await db.flush()

        exportable_case = DecisionCase(
            session_id=session.id,
            user_turn_id=user_turn.id,
            response_turn_id=response_turn.id,
            source="rtc_live_session",
            topic="lost_card",
            prompt=user_turn.content,
            response=response_turn.content,
            expected_response="Kartınızı güvene almak için önce doğrulama ile ilerleyelim.",
            decision="respond",
            approved="approved",
            label=["approved_for_training"],
            reviewer="ops-reviewer",
            notes="Debug export sample.",
            metadata_json={"route": "main"},
        )
        db.add(exportable_case)
        await db.commit()

        batch = await create_dpo_export(
            body=DPOExportCreateBody(created_by="phase-dpo-debug-test", approved="approved", mode="debug"),
            db=db,
        )
        assert batch.record_count == 1
        assert batch.payload_json[0]["input"] == user_turn.content
        assert batch.payload_json[0]["chosen"] == exportable_case.expected_response
        assert batch.payload_json[0]["rejected"] == exportable_case.response
        assert batch.payload_json[0]["metadata"]["case_id"] == exportable_case.id
        assert "system" in batch.payload_json[0]

    await engine.dispose()
