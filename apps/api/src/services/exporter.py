from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.models.decision import DecisionCase, ExportBatch, ExportBatchItem

SYSTEM_PROMPTS: dict[str, str] = {
    "general": (
        "You are a bank call-center assistant. Respond clearly, safely, and conservatively. "
        "Do not invent unsupported account-specific actions."
    ),
    "lost_card": (
        "You are a bank call-center assistant handling lost card requests. "
        "Respond clearly, safely, and with urgent next steps, and never invent account-specific actions you cannot verify."
    ),
    "loan_application": (
        "You are a bank call-center assistant helping with loan application questions. "
        "Explain the process simply, avoid promising approval, and only describe steps and requirements the bank can actually support."
    ),
    "account_block": (
        "You are a bank call-center assistant handling account block questions. "
        "Stay calm and precise, explain likely next steps, and avoid making unsupported claims about the exact cause or resolution status."
    ),
    "limit_increase": (
        "You are a bank call-center assistant helping with credit or card limit increase requests. "
        "Be concise, explain request channels and review factors, and never guarantee a limit increase outcome."
    ),
    "password_operations": (
        "You are a bank call-center assistant helping with password and access issues. "
        "Give secure, step-by-step guidance and avoid suggesting any action that weakens account security."
    ),
}


class ExportService:
    async def create_sft_export(
        self,
        db: AsyncSession,
        *,
        created_by: str = "",
        approved_state: str = "approved",
        topics: list[str] | None = None,
    ) -> ExportBatch:
        query = (
            select(DecisionCase)
            .options(selectinload(DecisionCase.assessments))
            .where(DecisionCase.approved == approved_state)
            .order_by(DecisionCase.created_at.asc())
        )
        if topics:
            query = query.where(DecisionCase.topic.in_(topics))

        result = await db.execute(query)
        cases = result.scalars().all()

        records: list[dict] = []
        export_batch = ExportBatch(
            format="sft",
            status="completed",
            created_by=created_by,
            filters_json={"approved": approved_state, "topics": topics or []},
            record_count=0,
            payload_json=[],
        )
        db.add(export_batch)
        await db.flush()

        for case in cases:
            assistant_text = (case.expected_response or "").strip() or (case.response or "").strip()
            if not assistant_text:
                continue
            records.append(
                {
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPTS.get(case.topic, SYSTEM_PROMPTS["general"])},
                        {"role": "user", "content": case.prompt},
                        {"role": "assistant", "content": assistant_text},
                    ],
                    "metadata": {
                        "case_id": case.id,
                        "session_id": case.session_id,
                        "topic": case.topic,
                        "source": case.source,
                        "label": case.label,
                        "reviewer": case.reviewer,
                        "notes": case.notes,
                        "decision": case.decision,
                    },
                }
            )
            db.add(
                ExportBatchItem(
                    export_batch_id=export_batch.id,
                    case_id=case.id,
                )
            )

        export_batch.record_count = len(records)
        export_batch.payload_json = records
        await db.commit()

        refreshed_batch = await db.scalar(
            select(ExportBatch)
            .options(selectinload(ExportBatch.items).selectinload(ExportBatchItem.decision_case))
            .where(ExportBatch.id == export_batch.id)
        )
        assert refreshed_batch is not None
        return refreshed_batch

    async def create_dpo_export(
        self,
        db: AsyncSession,
        *,
        created_by: str = "",
        approved_state: str = "approved",
        topics: list[str] | None = None,
        mode: str = "train",
    ) -> ExportBatch:
        query = (
            select(DecisionCase)
            .options(selectinload(DecisionCase.assessments))
            .where(DecisionCase.approved == approved_state)
            .order_by(DecisionCase.created_at.asc())
        )
        if topics:
            query = query.where(DecisionCase.topic.in_(topics))

        result = await db.execute(query)
        cases = result.scalars().all()

        records: list[dict] = []
        export_batch = ExportBatch(
            format="dpo",
            status="completed",
            created_by=created_by,
            filters_json={
                "approved": approved_state,
                "topics": topics or [],
                "requires_expected_response": True,
                "mode": mode,
            },
            record_count=0,
            payload_json=[],
        )
        db.add(export_batch)
        await db.flush()

        for case in cases:
            chosen_text = (case.expected_response or "").strip()
            rejected_text = (case.response or "").strip()
            if not chosen_text:
                continue
            if mode == "debug":
                record = {
                    "input": case.prompt,
                    "chosen": chosen_text,
                    "rejected": rejected_text,
                    "system": SYSTEM_PROMPTS.get(case.topic, SYSTEM_PROMPTS["general"]),
                    "metadata": {
                        "case_id": case.id,
                        "session_id": case.session_id,
                        "topic": case.topic,
                        "source": case.source,
                        "label": case.label,
                        "reviewer": case.reviewer,
                        "notes": case.notes,
                        "decision": case.decision,
                    },
                }
            else:
                record = {
                    "prompt": case.prompt,
                    "chosen": chosen_text,
                    "rejected": rejected_text,
                }
            records.append(record)
            db.add(
                ExportBatchItem(
                    export_batch_id=export_batch.id,
                    case_id=case.id,
                )
            )

        export_batch.record_count = len(records)
        export_batch.payload_json = records
        await db.commit()

        refreshed_batch = await db.scalar(
            select(ExportBatch)
            .options(selectinload(ExportBatch.items).selectinload(ExportBatchItem.decision_case))
            .where(ExportBatch.id == export_batch.id)
        )
        assert refreshed_batch is not None
        return refreshed_batch
