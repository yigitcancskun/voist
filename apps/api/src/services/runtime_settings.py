from dataclasses import asdict, dataclass
from threading import Lock

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.core.config import Settings
from src.models.settings import SystemSettings
from src.schemas.settings import HandoffSettingsPatch


@dataclass(slots=True)
class HandoffSettingsSnapshot:
    stt_confidence_weight: float
    emotion_delta_threshold: int
    max_sequential_errors: int


class RuntimeSettingsCache:
    SETTINGS_ROW_ID = 1

    def __init__(self, settings: Settings) -> None:
        self._defaults = HandoffSettingsSnapshot(
            stt_confidence_weight=settings.default_stt_confidence_weight,
            emotion_delta_threshold=settings.default_emotion_delta_threshold,
            max_sequential_errors=settings.default_max_sequential_errors,
        )
        self._handoff = self._defaults
        self._lock = Lock()

    async def load(self, session_factory: async_sessionmaker[AsyncSession]) -> HandoffSettingsSnapshot:
        async with session_factory() as session:
            row = await self._get_or_create_row(session)
            await session.commit()
            snapshot = self._to_snapshot(row)
        self.set_handoff(snapshot)
        return snapshot

    async def update_handoff(
        self,
        db: AsyncSession,
        payload: HandoffSettingsPatch,
    ) -> HandoffSettingsSnapshot:
        row = await self._get_or_create_row(db)
        updates = payload.model_dump(exclude_none=True)
        for field_name, value in updates.items():
            setattr(row, field_name, value)
        await db.flush()
        snapshot = self._to_snapshot(row)
        self.set_handoff(snapshot)
        return snapshot

    def get_handoff(self) -> HandoffSettingsSnapshot:
        with self._lock:
            return HandoffSettingsSnapshot(**asdict(self._handoff))

    def set_handoff(self, snapshot: HandoffSettingsSnapshot) -> None:
        with self._lock:
            self._handoff = snapshot

    async def _get_or_create_row(self, db: AsyncSession) -> SystemSettings:
        row = await db.scalar(select(SystemSettings).where(SystemSettings.id == self.SETTINGS_ROW_ID))
        if row is not None:
            return row
        row = SystemSettings(
            id=self.SETTINGS_ROW_ID,
            stt_confidence_weight=self._defaults.stt_confidence_weight,
            emotion_delta_threshold=self._defaults.emotion_delta_threshold,
            max_sequential_errors=self._defaults.max_sequential_errors,
        )
        db.add(row)
        await db.flush()
        return row

    def _to_snapshot(self, row: SystemSettings) -> HandoffSettingsSnapshot:
        return HandoffSettingsSnapshot(
            stt_confidence_weight=row.stt_confidence_weight,
            emotion_delta_threshold=row.emotion_delta_threshold,
            max_sequential_errors=row.max_sequential_errors,
        )
