"""Engine SQLAlchemy 2.0 asynchrone + fabrique d'AsyncSession (contrat section 1)."""
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

engine = create_async_engine(get_settings().db_url, pool_pre_ping=True)

SessionLocale = async_sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocale() as session:
        yield session
