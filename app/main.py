import logging
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.config import settings
from app.dependencies import file_queue, storage
from app.errors import ApiError
from app.repositories.database import engine, init_db
from app.routes import auth, catalog, travel
from app.schemas import ErrorDetails, ErrorResponse
from app.services.files import PassFiles

logger = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        await init_db()
        s3 = storage(settings())
        await s3.prepare()
        await PassFiles(s3, file_queue()).cleanup()
        async with httpx.AsyncClient(timeout=6) as client:
            app.state.client = client
            yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="Airline API",
    version="1.0.0",
    lifespan=lifespan,
    responses={
        422: {"model": ErrorResponse, "description": "Ошибка валидации запроса"},
        "default": {"model": ErrorResponse, "description": "Ошибка API"},
    },
    description="Зарегистрируйтесь, выполните login и вставьте access_token в Authorize.",
)
app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(travel.router)


def error(request: Request, status: int, code: str, message: str, fields=None):
    body = ErrorResponse(
        error=ErrorDetails(code=code, message=message, fields=fields or []),
        request_id=request.state.request_id,
    )
    return JSONResponse(
        body.model_dump(),
        status_code=status,
        headers={"WWW-Authenticate": "Bearer"} if status == 401 else None,
    )


@app.exception_handler(ApiError)
async def application_error(request: Request, exc: ApiError):
    return error(request, exc.status, exc.code, str(exc))


@app.exception_handler(IntegrityError)
async def constraint_error(request: Request, exc: IntegrityError):
    return error(
        request,
        409,
        "constraint",
        "Запись уже существует или связана с другими данными",
    )


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    return error(request, exc.status_code, "http_error", str(exc.detail))


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # В input может быть пароль. Клиенту возвращаем только поле и причину ошибки.
    fields = [
        {"field": ".".join(map(str, e["loc"])), "message": e["msg"]}
        for e in exc.errors()
    ]
    return error(request, 422, "validation", "Проверьте параметры запроса", fields)


# Middleware, добавленный последним, получает запрос первым.
# Логирование должно видеть и OPTIONS, которые CORS обрабатывает до роутов.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings().cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_log(request: Request, call_next):
    request.state.request_id = uuid4().hex
    start = perf_counter()
    try:
        response = await call_next(request)
        if (
            request.method == "OPTIONS"
            and response.status_code == 400
            and "origin" in request.headers
            and "access-control-request-method" in request.headers
        ):
            # Сохраняем решение CORSMiddleware о доступе при замене текста на JSON.
            denied = error(
                request, 400, "cors_denied", "Запрос отклонён правилами CORS"
            )
            for name, value in response.headers.items():
                if name.startswith("access-control-") or name == "vary":
                    denied.headers[name] = value
            response = denied
    except Exception as exc:  # noqa: BLE001 - последний обработчик для непредвиденных ошибок
        logger.error(
            "request_id=%s exception=%s", request.state.request_id, type(exc).__name__
        )
        response = error(request, 500, "internal", "Внутренняя ошибка")
    response.headers["X-Request-ID"] = request.state.request_id
    logger.info(
        "request_id=%s %s %s status=%d duration_ms=%.1f",
        request.state.request_id,
        request.method,
        request.url.path,
        response.status_code,
        (perf_counter() - start) * 1000,
    )
    return response
