import pytest
import pytest_asyncio

from app.dependencies import file_queue, storage
from app.errors import Conflict, IntegrationError
from app.main import app
from app.repositories.database import get_session, sessions
from app.services.files import PassFiles
from tests.test_api import create, schedule

pytestmark = pytest.mark.asyncio
ORIGINAL = b"%PDF-1.4\nOriginal\n%%EOF"
UPDATED = b"%PDF-1.4\nUpdated\n%%EOF"


class FakeStorage:
    # Здесь видны и файлы без ссылки в БД. Настоящий MinIO проверяет test_private_pdf.
    def __init__(self):
        self.objects = {}
        self.offline = False

    async def put(self, key, data):
        self.objects[key] = data

    async def read(self, key):
        return self.objects[key]

    async def remove(self, key):
        if self.offline:
            raise IntegrationError("S3")
        self.objects.pop(key, None)


async def upload(api, path, data):
    return await api.post(
        path + "/boarding-pass", files={"file": ("pass.pdf", data, "application/pdf")}
    )


@pytest_asyncio.fixture
async def booked(api):
    s3 = FakeStorage()
    app.dependency_overrides[storage] = lambda: s3
    flight, _ = await schedule(api)
    passenger = await create(api, "/passengers", {"full_name": "Иван Петров"})
    data = {"flight_id": flight, "passenger_id": passenger, "seat": 1}
    pk = await create(api, "/bookings", data)
    path = f"/bookings/{pk}"
    assert (await upload(api, path, ORIGINAL)).status_code == 200
    return path, data, s3


async def failed_transaction():
    # Доходим до конца обработчика и откатываем уже выполненные SQL-запросы.
    async with sessions.begin() as db:
        yield db
        raise Conflict("Тестовый откат транзакции")


@pytest.mark.parametrize("action", ["move", "cancel", "replace"])
async def test_failed_transaction_preserves_ticket(api, booked, action):
    path, data, s3 = booked
    before = s3.objects.copy()
    app.dependency_overrides[get_session] = failed_transaction
    if action == "move":
        response = await api.put(path, json={**data, "seat": 2})
    elif action == "cancel":
        response = await api.delete(path)
    else:
        response = await upload(api, path, UPDATED)
    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Тестовый откат транзакции"
    del app.dependency_overrides[get_session]
    assert (await api.get(path)).json()["seat"] == 1
    assert (await api.get(path + "/boarding-pass")).content == ORIGINAL
    assert s3.objects == before
    async with file_queue().batch() as keys:
        assert keys == []


async def test_failed_cleanup_retries_after_commit(api, booked):
    path, _, s3 = booked
    old_key = next(iter(s3.objects))
    s3.offline = True
    assert (await upload(api, path, UPDATED)).status_code == 200
    assert (await api.get(path + "/boarding-pass")).content == UPDATED
    assert old_key in s3.objects
    s3.offline = False
    # Новый экземпляр читает задание из PostgreSQL, как при перезапуске API.
    await PassFiles(s3, file_queue()).cleanup()
    assert list(s3.objects.values()) == [UPDATED]
    assert (await api.delete(path)).status_code == 204
    assert s3.objects == {}
