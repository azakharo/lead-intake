# Multi-stage сборка backend: зависимости в builder, рантайм на python:3.15-slim.
# Тег uv-образа python3.15-trixie-slim выбран потому, что python:3.15-slim — Debian 13 (trixie);
# совпадение glibc даёт перенос .venv между стейджами.

FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Сначала только манифесты: слой зависимостей кэшируется отдельно от кода.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY . .
RUN uv sync --frozen --no-dev

FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

RUN useradd --create-home --uid 10001 appuser

COPY --from=builder --chown=appuser:appuser /app /app

USER appuser

EXPOSE 8000

# Миграции при старте, затем сервер. DATABASE_URL и BACKEND_API_KEY приходят из окружения.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${BACKEND_PORT:-8000}"]
