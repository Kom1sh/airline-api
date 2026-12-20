from uuid import uuid4

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.schema import CreateSchema, DropSchema

from app.main import app
from app.repositories.database import engine, init_db


@pytest_asyncio.fixture
async def api():
    # A unique schema per test, never truncate the running application's tables.
    schema = f"test_{uuid4().hex}"
    engine.update_execution_options(schema_translate_map={None: schema})
    async with engine.begin() as conn:
        await conn.execute(CreateSchema(schema))
    try:
        await init_db()
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        async with engine.begin() as conn:
            await conn.execute(DropSchema(schema, cascade=True))
        await engine.dispose()
