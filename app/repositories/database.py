from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.models import Base

engine = create_async_engine(settings().database_url, pool_pre_ping=True)
sessions = async_sessionmaker(engine, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session():
    # Все репозитории в одном запросе используют общую транзакцию.
    # При исключении SQLAlchemy откатит изменения целиком.
    async with sessions.begin() as session:
        yield session
