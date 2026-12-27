import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.leads import router as leads_router
from app.core.config import get_settings
from app.db.session import engine

DESCRIPTION = """
Backend API системы приёма и онбординга B2B-лидов.

- Источник истины для данных лидов (PostgreSQL).
- Все эндпоинты `/api/v1/*`, кроме `GET /health`, требуют заголовок
  `X-API-Key`.
- Идемпотентный `POST /api/v1/leads`: дубликат по `email` или
  `company_domain` возвращает `200` с `duplicate=true`.
"""

TAGS_METADATA = [
    {
        "name": "leads",
        "description": "Создание, обогащение, скоринг и согласование B2B-лидов.",
    },
    {
        "name": "system",
        "description": "Служебные проверки работоспособности.",
    },
]

OPEN_PATHS = {"/health", "/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"}

app = FastAPI(
    title="Lead Intake API",
    version="0.1.0",
    description=DESCRIPTION,
    openapi_tags=TAGS_METADATA,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)
app.include_router(leads_router)


@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    if request.url.path in OPEN_PATHS:
        return await call_next(request)

    candidate = request.headers.get("X-API-Key", "")
    expected = get_settings().backend_api_key
    if not candidate or not secrets.compare_digest(candidate, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing X-API-Key"},
        )
    return await call_next(request)


@app.get(
    "/health",
    tags=["system"],
    summary="Проверка работоспособности",
    description="Проверяет доступность сервиса и подключение к PostgreSQL.",
    responses={
        200: {"description": "Сервис и БД доступны"},
        503: {"description": "БД недоступна"},
    },
)
def health() -> JSONResponse:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "error"})
    return JSONResponse(status_code=200, content={"status": "ok"})
