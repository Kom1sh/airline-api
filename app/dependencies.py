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
from app.repositories.database import get_session
from app.repositories.store import Airports, Bookings, Flights, Passengers, Users
from app.services.auth import AuthService
from app.services.catalog import Catalog
from app.services.travel import Travel

# scope="function" завершает транзакцию до отправки ответа клиенту.
DB = Annotated[AsyncSession, Depends(get_session, scope="function")]
Config = Annotated[Settings, Depends(settings)]


def auth_service(db: DB, config: Config):
    return AuthService(Users(db), config)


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


def admin(user: Current, auth: Auth):
    return auth.require_admin(user)


def catalog(db: DB):
    return Catalog(Airports(db), Flights(db), Bookings(db))


def storage(config: Config):
    return S3Storage(config)


def http_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.client


def weather(config: Config, client: Annotated[httpx.AsyncClient, Depends(http_client)]):
    return OpenMeteo(client, config.weather_url)


Schedule = Annotated[Catalog, Depends(catalog)]
Forecast = Annotated[OpenMeteo, Depends(weather)]


def travel(
    db: DB,
    user: Current,
    schedule: Schedule,
    s3: Annotated[S3Storage, Depends(storage)],
):
    return Travel(user.id, Passengers(db), Bookings(db), schedule, s3)


Trips = Annotated[Travel, Depends(travel)]
