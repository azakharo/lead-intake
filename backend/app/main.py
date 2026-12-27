import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.leads import router as leads_router
from app.core.config import get_settings
from app.db.session import engine

app = FastAPI(title="Lead Intake API")
app.include_router(leads_router)


@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    if request.url.path == "/health":
        return await call_next(request)

    candidate = request.headers.get("X-API-Key", "")
    expected = get_settings().backend_api_key
    if not candidate or not secrets.compare_digest(candidate, expected):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing X-API-Key"},
        )
    return await call_next(request)


@app.get("/health")
def health() -> JSONResponse:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "error"})
    return JSONResponse(status_code=200, content={"status": "ok"})
