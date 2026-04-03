import pytest

from src.core.config import Settings
from src.models.settings import SystemSettings
from src.schemas.settings import HandoffSettingsPatch
from src.services.runtime_settings import RuntimeSettingsCache


class FakeScalarResult:
    def __init__(self, row):
        self._row = row


class FakeSession:
    def __init__(self, row: SystemSettings | None = None):
        self.row = row

    async def scalar(self, _query):
        return self.row

    def add(self, row: SystemSettings) -> None:
        self.row = row

    async def flush(self) -> None:
        return None


class FakeSessionContext:
    def __init__(self, session: FakeSession):
        self._session = session
        self.committed = False

    async def __aenter__(self) -> FakeSession:
        return self._session

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


class FakeSessionFactory:
    def __init__(self, session: FakeSession):
        self.session = session
        self.commit_count = 0

    def __call__(self) -> FakeSessionContext:
        context = FakeSessionContext(self.session)
        original_commit = getattr(self.session, "commit", None)

        async def commit() -> None:
            self.commit_count += 1

        self.session.commit = commit
        self.session._original_commit = original_commit
        return context


@pytest.mark.asyncio
async def test_runtime_settings_cache_loads_and_updates_db():
    cache = RuntimeSettingsCache(Settings())
    session = FakeSession()
    session_factory = FakeSessionFactory(session)
    snapshot = await cache.load(session_factory)

    assert snapshot.emotion_delta_threshold == 15
    assert session.row is not None

    updated = await cache.update_handoff(
        session,
        HandoffSettingsPatch(
            stt_confidence_weight=0.45,
            emotion_delta_threshold=11,
            max_sequential_errors=4,
        ),
    )

    assert updated.max_sequential_errors == 4
    assert cache.get_handoff().stt_confidence_weight == 0.45
    assert session.row is not None
    assert session.row.emotion_delta_threshold == 11
