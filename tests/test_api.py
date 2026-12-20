import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.config import settings
from app.dependencies import http_client, storage
from app.promote import promote

pytestmark = pytest.mark.asyncio
ACCOUNT = {"email": "one@example.com", "password": "testing-only"}
AIRPORT = {
    "city": "Москва",
    "name": "Шереметьево",
    "iata": "SVO",
    "latitude": 55.97,
    "longitude": 37.41,
}
DEST = {
    "city": "Сочи",
    "name": "Сочи",
    "iata": "AER",
    "latitude": 43.45,
    "longitude": 39.95,
}


def headers(token):
    return {"Authorization": f"Bearer {token}"}


async def register(api, email=ACCOUNT["email"]):
    data = {**ACCOUNT, "email": email}
    result = await api.post("/auth/register", json=data)
    assert result.status_code == 201, result.text
    assert "password_hash" not in result.json()
    pair = (await api.post("/auth/login", json=data)).json()
    api.headers.update(headers(pair["access_token"]))
    return pair


async def create(api, path, payload):
    response = await api.post(path, json=payload)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def schedule(api):
    await register(api)
    await promote(ACCOUNT["email"])
    first = await create(api, "/airports", AIRPORT)
    second = await create(api, "/airports", DEST)
    start = datetime.now(UTC) + timedelta(days=2)
    flight = {
        "number": "SU123",
        "origin_id": first,
        "destination_id": second,
        "departure": start.isoformat(),
        "arrival": (start + timedelta(hours=3)).isoformat(),
        "capacity": 2,
    }
    pk = await create(api, "/flights", flight)
    return pk, flight


async def test_authentication(api):
    result = await api.get("/flights")
    assert result.status_code == 401
    assert result.json()["request_id"] == result.headers["x-request-id"]
    bad = await api.post("/auth/register", json={**ACCOUNT, "password": "я" * 40})
    assert bad.status_code == 422 and "яя" not in bad.text
    pair = await register(api)
    assert (await api.post("/auth/register", json=ACCOUNT)).status_code == 409
    assert (await api.post("/airports", json=AIRPORT)).status_code == 403
    assert (
        await api.get("/users/me", headers=headers(pair["refresh_token"]))
    ).status_code == 401
    assert (
        await api.post("/auth/refresh", json={"refresh_token": pair["access_token"]})
    ).status_code == 401

    async def rotate():
        return await api.post(
            "/auth/refresh", json={"refresh_token": pair["refresh_token"]}
        )

    responses = await asyncio.gather(rotate(), rotate())
    assert sorted(r.status_code for r in responses) == [200, 401]
    api.headers.update(
        headers(
            next(r.json()["access_token"] for r in responses if r.status_code == 200)
        )
    )
    assert (await api.get("/users/me")).json()["email"] == ACCOUNT["email"]
    changed = {**ACCOUNT, "password": "new-testing-only"}
    assert (await api.put("/users/me", json=changed)).status_code == 200
    assert (await api.get("/users/me")).status_code == 401
    assert (await api.post("/auth/login", json=ACCOUNT)).status_code == 401
    token = (await api.post("/auth/login", json=changed)).json()["access_token"]
    assert (await api.delete("/users/me", headers=headers(token))).status_code == 204


async def test_catalog(api):
    pk, flight = await schedule(api)
    assert len((await api.get("/airports?limit=1&offset=1")).json()) == 1
    assert (await api.get("/airports?city=Сочи")).json()[0]["iata"] == "AER"
    assert (await api.get("/flights?destination_id=1")).json() == []
    assert (await api.get("/flights?destination_id=2&only_available=true")).json()[0][
        "available"
    ] == 2
    assert (await api.get("/flights?departure_from=invalid")).status_code == 422
    assert (
        await api.post("/flights", json={**flight, "origin_id": 2})
    ).status_code == 422
    assert (
        await api.post("/flights", json={**flight, "origin_id": 77})
    ).status_code == 404
    assert (
        await api.post("/flights", json={**flight, "arrival": flight["departure"]})
    ).status_code == 422
    assert (await api.put(f"/flights/{pk}", json={**flight, "capacity": 3})).json()[
        "capacity"
    ] == 3
    assert (await api.delete("/airports/1")).status_code == 409
    assert (await api.delete(f"/flights/{pk}")).status_code == 204
    assert (
        await api.put("/airports/1", json={**AIRPORT, "name": "Москва"})
    ).status_code == 200
    assert (await api.get("/airports/1")).json()["name"] == "Москва"
    assert (await api.delete("/airports/1")).status_code == 204


async def test_reservations(api):
    pk, flight = await schedule(api)
    for name in ("Иван Иванов", "Анна Иванова"):
        await create(api, "/passengers", {"full_name": name})
    data = {"flight_id": pk, "seat": 1, "passenger_id": 1}
    a, b = await asyncio.gather(
        *(api.post("/bookings", json={**data, "passenger_id": i}) for i in [1, 2])
    )
    assert sorted([a.status_code, b.status_code]) == [201, 409]
    winner = (a if a.status_code == 201 else b).json()
    data["passenger_id"] = winner["passenger_id"]
    path = f"/bookings/{winner['id']}"
    assert (await api.get(path)).json() == winner
    assert (await api.post("/bookings", json={**data, "seat": 2})).status_code == 409
    assert (await api.put(path, json={**data, "seat": 3})).status_code == 409
    assert (await api.put(path, json={**data, "seat": 2})).status_code == 200
    assert (await api.put(f"/flights/{pk}", json=flight)).status_code == 409
    assert (await api.delete(f"/flights/{pk}")).status_code == 409
    assert (await api.get(f"/flights/{pk}")).json()["available"] == 1
    await create(api, "/bookings", {**data, "passenger_id": 3 - data["passenger_id"]})
    assert (await api.get("/flights?only_available=true")).json() == []
    assert (await api.delete(path)).status_code == 204
    passenger = f"/passengers/{data['passenger_id']}"
    assert (
        await api.put(passenger, json={"full_name": "Иван Петров"})
    ).status_code == 200
    assert (await api.get(passenger)).json()["full_name"] == "Иван Петров"
    assert (await api.delete(passenger)).status_code == 204


async def test_private_pdf(api):
    await storage(settings()).prepare()
    pk, _ = await schedule(api)
    owner = dict(api.headers)
    pid = await create(api, "/passengers", {"full_name": "Иван Иванов"})
    data = {"flight_id": pk, "seat": 1, "passenger_id": pid}
    booking = await create(api, "/bookings", data)
    path = f"/bookings/{booking}/boarding-pass"

    async def upload(content):
        return await api.post(
            path, files={"file": ("test.pdf", content, "application/pdf")}
        )

    assert (await upload(b"oops")).status_code == 415
    assert (await upload(b"x" * (5 * 1024 * 1024 + 1))).status_code == 413
    pdf = b"%PDF-1.4\n%%EOF"
    assert (await upload(pdf)).status_code == 200
    assert (await api.get(path)).content == pdf
    await register(api, "two@example.com")
    assert (await api.get("/passengers")).json() == []
    assert (await api.get("/bookings")).json() == []
    assert (await api.get(path)).status_code == 404
    assert (await api.delete(f"/bookings/{booking}")).status_code == 404
    assert (await api.post("/bookings", json={**data, "seat": 2})).status_code == 404
    api.headers.update(owner)
    assert (
        await api.put(f"/bookings/{booking}", json={**data, "seat": 2})
    ).status_code == 200
    assert (await api.get(path)).status_code == 404


async def test_weather(api):
    pk, _ = await schedule(api)

    def mock(request):
        assert request.url.params["latitude"] == str(DEST["latitude"])
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": "2026-01-01T10:00",
                    "temperature_2m": 8,
                    "wind_speed_10m": 9,
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        from app.main import app

        app.dependency_overrides[http_client] = lambda: client
        assert (await api.get(f"/flights/{pk}/weather")).json()["airport"] == "AER"
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda req: httpx.Response(503))
    ) as offline:
        app.dependency_overrides[http_client] = lambda: offline
        assert (await api.get(f"/flights/{pk}/weather")).status_code == 502


async def test_cors_and_swagger(api):
    assert "SwaggerUIBundle" in (await api.get("/docs")).text
    paths = (await api.get("/openapi.json")).json()["paths"]
    for entity in ("airports", "flights", "passengers", "bookings"):
        assert {"post", "get"} <= paths[f"/{entity}"].keys()
        assert {"get", "put", "delete"} <= paths[f"/{entity}/{{pk}}"].keys()
    for origin, expected in [
        (settings().cors_origins[0], 200),
        ("https://denied.example.com", 400),
    ]:
        response = await api.options(
            "/flights",
            headers={"Origin": origin, "Access-Control-Request-Method": "GET"},
        )
        assert response.status_code == expected


async def test_departed_flight(api):
    from unittest.mock import patch

    pk, flight = await schedule(api)
    await create(api, "/passengers", {"full_name": "Иван Петров"})
    with patch("app.services.catalog.datetime") as clock:
        clock.now.return_value = datetime.fromisoformat(flight["departure"])
        assert (await api.get(f"/flights/{pk}/seats")).json() == []
        assert (await api.get(f"/flights/{pk}")).json()["available"] == 0
    with patch("app.services.travel.datetime") as clock:
        clock.now.return_value = datetime.fromisoformat(flight["departure"])
        result = await api.post(
            "/bookings", json={"flight_id": pk, "seat": 1, "passenger_id": 1}
        )
        assert result.status_code == 409


async def test_seat_map(api):
    flight_id, _ = await schedule(api)
    path = f"/flights/{flight_id}/seats"
    assert (await api.get(path)).json() == [1, 2]

    passenger_id = await create(api, "/passengers", {"full_name": "Иван Петров"})
    data = {"flight_id": flight_id, "passenger_id": passenger_id, "seat": 1}
    pk = await create(api, "/bookings", data)
    assert (await api.get(path)).json() == [2]

    # Если отправить тот же PUT дважды, место остаётся за тем же пассажиром.
    for _ in range(2):
        result = await api.put(f"/bookings/{pk}", json={**data, "seat": 2})
        assert result.status_code == 200
        assert (await api.get(path)).json() == [1]

    assert (await api.delete(f"/bookings/{pk}")).status_code == 204
    assert (await api.get(path)).json() == [1, 2]


async def test_private_booking(api):
    flight_id, _ = await schedule(api)
    passenger_id = await create(api, "/passengers", {"full_name": "Анна Иванова"})
    data = {"flight_id": flight_id, "passenger_id": passenger_id, "seat": 2}
    pk = await create(api, "/bookings", data)

    await register(api, "other@example.com")
    missing = await api.get("/bookings/999")
    other = await api.get(f"/bookings/{pk}")
    assert missing.status_code == other.status_code == 404
    assert missing.json()["error"] == other.json()["error"]
    assert (await api.put(f"/bookings/{pk}", json=data)).status_code == 404
    assert (await api.get(f"/flights/{flight_id}/seats")).json() == [1]


async def test_search_period(api):
    pk, flight = await schedule(api)
    start = flight["departure"]
    end = flight["arrival"]
    result = await api.get(
        "/flights", params={"departure_from": start, "departure_to": end}
    )
    assert [row["id"] for row in result.json()] == [pk]
    assert (await api.get("/flights", params={"departure_to": start})).json() == []
    result = await api.get(
        "/flights", params={"departure_from": end, "departure_to": start}
    )
    assert result.status_code == 422
