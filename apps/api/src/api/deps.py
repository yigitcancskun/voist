from collections.abc import AsyncGenerator

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.container import ServiceContainer


def get_container(request: Request) -> ServiceContainer:
    return request.app.state.container


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    container = get_container(request)
    async with container.session_factory() as session:
        yield session

