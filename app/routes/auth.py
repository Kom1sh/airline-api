from fastapi import APIRouter

from app.dependencies import Auth, Current
from app.schemas import Account, Credentials, Refresh, Tokens

router = APIRouter(tags=["Аккаунт"])


@router.post("/auth/register", response_model=Account, status_code=201)
async def register(data: Credentials, service: Auth):
    return await service.register(data)


@router.post("/auth/login", response_model=Tokens)
async def login(data: Credentials, service: Auth):
    return await service.login(data)


@router.post("/auth/refresh", response_model=Tokens)
async def refresh(data: Refresh, service: Auth):
    return await service.rotate(data.refresh_token)


@router.get("/users/me", response_model=Account)
async def account(user: Current):
    return user


@router.put("/users/me", response_model=Account)
async def update_account(data: Credentials, user: Current, service: Auth):
    return await service.update(user, data)


@router.delete("/users/me", status_code=204)
async def delete_account(user: Current, service: Auth):
    await service.delete(user)
