# ADR-0009: Топология окружений — Docker для сервисов, нативный uv для backend в dev

**Status:** Accepted

**Context:** Локальная разработка на Windows 10 Pro с Docker Desktop; production на VPS.

**Decision:** Dev: Postgres и n8n в Docker (`docker-compose.dev.yml`), FastAPI — нативно через `uv`/`.venv` с hot-reload; бот aiogram — также нативно. Связь n8n → FastAPI через `http://docker.internal:<PORT>`. Telegram — long polling, туннели не нужны. Production: все сервисы в контейнерах (`n8n`, `fastapi-backend`, `postgres`, `bot`) через единый `docker-compose.yml`, внутренняя сеть `backend-net`, без наружных портов БД и API, конфигурация через `.env`.

**Consequences:**

- (+) Быстрый дебаг backend и бота локально.
- (−) Dev- и prod-топологии различаются; различия фиксируются в `docker-compose.dev.yml` и `docker-compose.yml`.
