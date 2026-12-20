from typing import Annotated

import httpx
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.storage import S3Storage
from app.adapters.weather import OpenMeteo
from app.config import Settings, settings
from app.errors import Unauthorized
from app.models import User
from app.repositories.database import get_session, sessions
from app.repositories.files import FileQueue
from app.repositories.store import Airports, Bookings, Flights, Passengers, Users
from app.services.auth import AuthService
from app.services.catalog import Catalog
from app.services.files import PassFiles
from app.services.travel import Travel

# FastAPI использует одну сессию для всех репозиториев запроса.
# scope="function" завершает транзакцию до отправки ответа клиенту.
DB = Annotated[AsyncSession, Depends(get_session, scope="function")]
Config = Annotated[Settings, Depends(settings)]


def users(db: DB):
    return Users(db)


def airports(db: DB):
    return Airports(db)


def flights(db: DB):
    return Flights(db)


def passengers(db: DB):
    return Passengers(db)


def bookings(db: DB):
    return Bookings(db)


def file_queue():
    return FileQueue(sessions)


def auth_service(repo: Annotated[Users, Depends(users)], config: Config):
    return AuthService(repo, config)


Auth = Annotated[AuthService, Depends(auth_service)]


async def identity(
    auth: Auth,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))
    ],
):
    if not credentials:
        raise Unauthorized()
    return await auth.authenticate(credentials.credentials)


Current = Annotated[User, Depends(identity)]
BookingRepo = Annotated[Bookings, Depends(bookings)]


def admin(user: Current, auth: Auth):
    return auth.require_admin(user)


def catalog(
    airport_repo: Annotated[Airports, Depends(airports)],
    flight_repo: Annotated[Flights, Depends(flights)],
    booking_repo: BookingRepo,
):
    return Catalog(airport_repo, flight_repo, booking_repo)


def storage(config: Config):
    return S3Storage(config)


async def pass_files(
    s3: Annotated[S3Storage, Depends(storage)],
    queue: Annotated[FileQueue, Depends(file_queue)],
):
    # Эта зависимость живёт до конца запроса. Транзакция брони к этому моменту
    # уже завершена, поэтому очередь видит только подтверждённые удаления.
    files = PassFiles(s3, queue)
    try:
        yield files
    except Exception:
        if files.uploaded_key:
            await files.cleanup(rolled_back=True)
        raise
    else:
        if files.changed:
            await files.cleanup()


def http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.client


def weather(config: Config, client: Annotated[httpx.AsyncClient, Depends(http_client)]):
    return OpenMeteo(client, config.weather_url)


Schedule = Annotated[Catalog, Depends(catalog)]
Forecast = Annotated[OpenMeteo, Depends(weather)]


def travel(
    user: Current,
    schedule: Schedule,
    passenger_repo: Annotated[Passengers, Depends(passengers)],
    booking_repo: BookingRepo,
    files: Annotated[PassFiles, Depends(pass_files)],
):
    return Travel(user.id, passenger_repo, booking_repo, schedule, files)


Trips = Annotated[Travel, Depends(travel)]
