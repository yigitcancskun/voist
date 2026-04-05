from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.core.config import Settings
from src.db.base import Base
from src import models  # noqa: F401


def create_engine(settings: Settings) -> AsyncEngine:
    database_url = settings.resolved_database_url
    return create_async_engine(database_url, echo=False, future=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await cleanup_legacy_schema(connection)


async def cleanup_legacy_schema(connection) -> None:
    dialect = connection.dialect.name
    legacy_tables = (
        "dpocandidate",
        "emotionsample",
        "judgeevaluation",
        "operatorreview",
        "systemsettings",
    )
    legacy_columns = (
        ("callsession", "emotion_score"),
        ("callsession", "latest_emotion_delta"),
    )

    if dialect == "postgresql":
        for table_name in legacy_tables:
            await connection.execute(text(f'DROP TABLE IF EXISTS "{table_name}" CASCADE'))
        for table_name, column_name in legacy_columns:
            await connection.execute(
                text(f'ALTER TABLE "{table_name}" DROP COLUMN IF EXISTS "{column_name}"')
            )
        return

    if dialect == "sqlite":
        for table_name in legacy_tables:
            await connection.execute(text(f'DROP TABLE IF EXISTS "{table_name}"'))


async def get_db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncGenerator[AsyncSession, None]:
    async with session_factory() as session:
        yield session
