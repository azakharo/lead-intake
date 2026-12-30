# Multi-stage сборка bot: зависимости в builder, рантайм на python:3.15-slim.
# Тег uv-образа python3.15-trixie-slim совпадает по Debian-базе с python:3.15-slim.

FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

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

# Telegram-бот работает через long polling, портов не слушает.
CMD ["python", "-m", "app.main"]
