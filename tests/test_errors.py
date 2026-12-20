import logging

import httpx
import pytest
import pytest_asyncio

from app.config import settings
from app.dependencies import airports, identity
from app.main import app
from app.models import User
from app.schemas import ErrorResponse

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        try:
            yield client
        finally:
            app.dependency_overrides.clear()


@pytest.mark.parametrize("reason", ["allowed", "origin", "method", "header"])
async def test_preflight(client, caplog, reason):
    caplog.set_level(logging.INFO, logger="uvicorn.error")
    origin = settings().cors_origins[0]
    headers = {
        "Origin": "https://denied.example.com" if reason == "origin" else origin,
        "Access-Control-Request-Method": "PATCH" if reason == "method" else "GET",
        "Access-Control-Request-Headers": "X-Unknown"
        if reason == "header"
        else "Authorization",
    }
    response = await client.options("/flights", headers=headers)
    request_id = response.headers["X-Request-ID"]
    assert f"request_id={request_id} OPTIONS /flights" in caplog.text
    assert "Origin" in response.headers["Vary"]
    if reason == "origin":
        assert "Access-Control-Allow-Origin" not in response.headers
    else:
        assert response.headers["Access-Control-Allow-Origin"] == origin
    if reason == "allowed":
        assert response.status_code == 200
    else:
        assert response.status_code == 400
        body = ErrorResponse.model_validate(response.json())
        assert body.request_id == request_id
        assert body.error.code == "cors_denied"


async def test_documented_errors(client):
    spec = (await client.get("/openapi.json")).json()
    for path in spec["paths"].values():
        for operation in path.values():
            for status in ("422", "default"):
                content = operation["responses"][status]["content"]
                assert (
                    content["application/json"]["schema"]["$ref"]
                    == "#/components/schemas/ErrorResponse"
                )

    response = await client.post(
        "/auth/register", json={"email": "bad", "password": "short"}
    )
    assert response.status_code == 422
    body = ErrorResponse.model_validate(response.json())
    assert body.request_id == response.headers["X-Request-ID"]
    assert {field.field for field in body.error.fields} == {
        "body.email",
        "body.password",
    }
    assert "short" not in response.text


async def test_repository_override(client):
    # Подменяем только репозиторий. Роут и сервис работают как в приложении.
    class EmptyAirports:
        async def list(self, page, city):
            assert city == "Сочи"
            return []

    app.dependency_overrides[airports] = EmptyAirports
    app.dependency_overrides[identity] = lambda: User(id=1)
    response = await client.get("/airports", params={"city": "Сочи"})
    assert response.status_code == 200
    assert response.json() == []
