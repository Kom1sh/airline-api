from datetime import UTC, datetime, timedelta
from uuid import uuid4

import bcrypt
import jwt
from anyio import to_thread

from app.config import Settings
from app.errors import Forbidden, Unauthorized
from app.models import User
from app.repositories.store import Users
from app.schemas import Credentials, Tokens


async def hash_password(data: Credentials) -> str:
    raw = data.password.get_secret_value().encode()
    # bcrypt занимает процессор. Пока он работает в отдельном потоке,
    # API может принимать другие запросы.
    hashed = await to_thread.run_sync(bcrypt.hashpw, raw, bcrypt.gensalt())
    return hashed.decode()


class AuthService:
    def __init__(self, users: Users, config: Settings):
        self.users = users
        self.key = config.jwt_secret.get_secret_value()
        self.access = timedelta(minutes=config.access_minutes)
        self.refresh = timedelta(days=config.refresh_days)

    async def register(self, data: Credentials):
        return await self.users.save(
            User(email=data.email.lower(), password_hash=await hash_password(data))
        )

    async def login(self, data: Credentials):
        user = await self.users.by_email(data.email.lower(), lock=True)
        if user is None or not await to_thread.run_sync(
            bcrypt.checkpw,
            data.password.get_secret_value().encode(),
            user.password_hash.encode(),
        ):
            raise Unauthorized()
        return await self._issue(user)

    async def _issue(self, user: User):
        now = datetime.now(UTC)
        # В БД хранится только id последнего refresh-токена.
        # После обновления старый токен больше не подходит.
        user.refresh_id = uuid4().hex
        await self.users.save(user)
        claims = {"sub": str(user.id), "iat": now, "ver": user.version}
        return Tokens(
            access_token=jwt.encode(
                {
                    **claims,
                    "kind": "access",
                    "exp": now + self.access,
                    "jti": uuid4().hex,
                },
                self.key,
                algorithm="HS256",
            ),
            refresh_token=jwt.encode(
                {
                    **claims,
                    "kind": "refresh",
                    "exp": now + self.refresh,
                    "jti": user.refresh_id,
                },
                self.key,
                algorithm="HS256",
            ),
        )

    async def authenticate(self, token: str, *, refresh=False):
        try:
            claims = jwt.decode(
                token,
                self.key,
                algorithms=["HS256"],
                options={"require": ["exp", "iat", "jti", "sub", "kind", "ver"]},
            )
            user_id = int(claims["sub"])
        except (jwt.InvalidTokenError, ValueError, TypeError):
            raise Unauthorized() from None
        if claims["kind"] != ("refresh" if refresh else "access"):
            raise Unauthorized()
        # Два запроса на обновление с одним токеном должны пройти по очереди.
        user = await self.users.get(user_id, lock=refresh)
        if (
            not user
            or claims["ver"] != user.version
            or (refresh and user.refresh_id != claims["jti"])
        ):
            raise Unauthorized()
        return user

    async def rotate(self, token: str):
        user = await self.authenticate(token, refresh=True)
        return await self._issue(user)

    async def update(self, user: User, data: Credentials):
        account = await self.users.get(user.id, lock=True)
        if not account:
            raise Unauthorized()
        account.email = data.email.lower()
        account.password_hash = await hash_password(data)
        # Токены, выданные до смены пароля или почты, перестают работать.
        account.version += 1
        account.refresh_id = None
        return await self.users.save(account)

    async def delete(self, user: User):
        await self.users.delete(user)

    @staticmethod
    def require_admin(user: User):
        if not user.admin:
            raise Forbidden()
        return user
