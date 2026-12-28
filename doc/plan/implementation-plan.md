# План реализации: B2B Lead Intake & Onboarding Automation

Основа: `doc/spec/PRD.md`, ADR-0001…0011. Репозиторий пуст (только `doc/`). Порядок этапов подчинён зависимостям: сначала БД и API (source of truth), затем бот и workflows, в конце — production-топология.

---

## Этап 0. Каркас репозитория

- [x] Инициализировать структуру из PRD §5: `backend/`, `bot/`, `n8n/workflows/`
- [x] `.env.example` со всеми переменными из PRD §6 (+ порт FastAPI, например `BACKEND_PORT`)
- [x] `docker-compose.dev.yml`: только `postgres` и `n8n` (ADR-0009); healthcheck Postgres, volume для n8n, `N8N_ENCRYPTION_KEY` из `.env`
- [x] `backend/`: `uv init`, `pyproject.toml`, структура `app/api|core|db`

**Проверка:** `docker compose -f docker-compose.dev.yml up -d` поднимает Postgres и n8n; `uv run pytest` проходит (пустой сьют). — **Выполнено 26.12.2026:** контейнеры `lead_intake-postgres-1` (healthy) и `lead_intake-n8n-1` подняты на локальных образах (`postgres:16-alpine`, `n8nio/n8n:latest`, запуск через `--pull never`), `/healthz` отвечает `{"status":"ok"}`; `uv run pytest` — 1 passed. Дополнительно добавлены `.gitignore` и локальный `.env` (в Git не попадает).

## Этап 1. Модель данных и миграции (backend)

- [x] SQLAlchemy-модель `leads` — все поля из PRD §4, включая `manager_message_id` (ADR-0007), `enrichment_data` JSONB, enum статусов: `new`, `rejected_auto`, `pending_approval`, `approved`, `rejected`
- [x] Unique + index на `email` (ADR-0004), index на `company_domain`
- [x] Alembic: init, autogenerate первая миграция
- [x] Timestamps UTC (`created_at`, `updated_at`)

**Проверка:** `uv run --env-file ../.env alembic upgrade head` на dev-Postgres; `\d leads` показывает constraints (unique, indexes). — **Выполнено 26.12.2026:** `uv run --env-file ../.env alembic upgrade head` создал таблицу `leads`; `\d leads` показывает `ix_leads_email` UNIQUE и `ix_leads_company_domain`; `downgrade base` + повторный `upgrade head` и `alembic check` — без расхождений; `uv run --env-file ../.env pytest -q` — 1 passed. Для проверки контейнер `postgres` пересоздан на `postgres:16-alpine`. `.env` загружается launcher'ом (`uv --env-file`), приложение читает только переменные окружения.

## Этап 2. FastAPI: эндпоинты

- [x] `GET /health` — пинг БД, без авторизации (для Docker healthcheck)
- [x] `POST /api/v1/leads` — Pydantic-схема входа; идемпотентность: существующий `email`/`domain` → HTTP 200 + флаг дубликата (ADR-0004); статус `new` или `rejected_auto`
- [x] `PATCH /api/v1/leads/{id}` — сохранение `enrichment_data`, `ai_score`, `ai_summary`, `draft_proposal`; статус → `pending_approval`
- [x] `POST /api/v1/leads/{id}/decision` — `approve`/`reject`; генерация API-ключа для onboarding при approve; HTTP 409 на повторный decision по терминальному статусу (ADR-0007)
- [x] `GET /api/v1/leads/{id}` — полная карточка
- [x] Middleware `X-API-Key` на всё, кроме `/health` (ADR-0010)
- [x] Тесты pytest: позитив/негатив на каждый эндпоинт, дубликат, конфликт decision, авторизация

**Проверка:** `uv run pytest` зелёный; ручные запросы через httpie (`http`). — **Выполнено 27.12.2026:** добавлены `app/main.py` (`/health`, middleware `X-API-Key`), `app/api/leads.py`, `app/api/schemas.py`, `app/db/session.py`; `uv run --env-file ../.env pytest -q` — 20 passed. Ручной прогон через httpie: `/health` 200 без ключа, без ключа API → 401; создание `201`, дубликат по email → `200` с `duplicate=true` и тем же `id`, `PATCH` → `pending_approval`, `approve` → `approved` с `onboarding_api_key`, повторный decision → `409`, `GET` → полная карточка. `PATCH` для `rejected_auto` и терминальных статусов → `409`; `company_domain` выводится из email, если не передан.

## Этап 3. Telegram-бот (aiogram v3)

- [x] `bot/`: aiogram v3, long polling (ADR-0002)
- [x] FSM-диалог: Имя → Рабочий Email → Компания → Описание; валидация на каждом шаге, повтор при ошибке ввода
- [x] Отправка заявки в n8n webhook + retry при недоступности (ADR-0008)
- [x] Запуск нативно в dev (ADR-0009)

**Проверка:** диалог в Telegram проходит, заявка долетает до webhook (видна в executions n8n). — **Выполнено 28.12.2026:** `bot/` — отдельный uv-проект (aiogram 3.34.0, httpx, pydantic-settings); FSM `LeadForm` с валидацией каждого шага, `/cancel`, fallback; `N8nClient` шлёт `POST N8N_WEBHOOK_URL` с контрактом `LeadPayload` (`contact_name`, `email`, `company_name`, `raw_request`, `telegram_user_id`), повторяет сетевые ошибки и `5xx` с экспоненциальным backoff, `4xx` не повторяет, после исчерпания попыток оставляет данные в FSM и показывает кнопку `Повторить отправку`. Запуск в dev: `uv run --env-file ../.env python -m app.main` (переменные и контракт — в `bot/README.md`, `.env.example` дополнен `N8N_WEBHOOK_URL`). `uv run pytest -q` — 25 passed; `uv run ruff check .` — чисто; `uv run basedpyright` — 0 ошибок. Живой прогон в Telegram (`@LeadInputBot`, long polling) прошёл, `POST /webhook/lead-intake` дошёл до локального тестового приёмника с корректным JSON. Проверка появления execution в n8n — после Этапа 4 (Workflow 1 ещё не создан).

## Этап 4. n8n Workflow 1 — Lead Intake & Scoring

- [ ] Webhook (заявки бота и внешние POST)
- [ ] Backend-предпосылка: миграция Alembic на колонку `ai_rationale` + расширение Pydantic-схем `PATCH`/`GET` и тестов (PRD §4, ADR-0011)
- [ ] Обновить тексты бота: подсказка шага «Задача» — попросить тип документов и объём в месяц (PRD §3, §1)
- [ ] Code Node: нормализация (trim, lowerCase email), проверка публичных почтовых доменов (константа-список), извлечение домена (ADR-0003)
- [ ] Ветка отсева: `POST /api/v1/leads` со статусом `rejected_auto`, вежливый ответ клиенту в Telegram
- [ ] Основная ветка: `POST /api/v1/leads` → распознавание дубля по флагу, стоп ветки (ADR-0004)
- [ ] Enrichment: HTTP Request к `https://<company_domain>`, извлечение `<title>`/`<meta description>` в Code Node, timeout + fail-soft fallback (ADR-0005)
- [ ] OpenRouter: structured output JSON (`score`, `industry`, `summary`, `rationale`, `draft_proposal`) по rubric-критериям (ADR-0011), retry при невалидном JSON (ADR-0006); per-node retry на HTTP-нодах (ADR-0008)
- [ ] `PATCH /api/v1/leads/{id}`, статус → `pending_approval`
- [ ] Карточка менеджеру в `TELEGRAM_MANAGER_CHAT_ID` с inline-кнопками `[✅ Одобрить]` / `[❌ Отклонить]`; в карточке `score` + `rationale` (ADR-0011); `manager_message_id` сохраняется в БД (ADR-0007)
- [ ] Экспорт JSON в `n8n/workflows/`

**Проверка:** тестовая заявка проходит весь путь до карточки менеджера; SPA-домен с пустыми тегами не ломает pipeline.

## Этап 5. n8n Workflow 2 — Manager Decision

- [ ] Telegram Trigger на callback query
- [ ] Code Node: парсинг `lead_id` и `action` из `callback_data`
- [ ] `POST /api/v1/leads/{id}/decision`
- [ ] Approve: приветствие клиенту в Telegram (через `telegram_user_id`), `editMessageText` карточки менеджера — кнопки прочь, статус `✅ Одобрено`
- [ ] Reject: карточка `❌ Отклонено`, статус `rejected` в БД
- [ ] Повторное нажатие → 409 от FastAPI, сообщение не меняется
- [ ] Экспорт JSON в `n8n/workflows/`

**Проверка:** оба сценария вручную; повторный клик безопасен.

## Этап 6. n8n Workflow 3 — Global Error Handler

- [ ] Error Trigger (ADR-0008)
- [ ] Code Node: workflow, упавшая нода, текст ошибки, execution URL
- [ ] Алерт в `TELEGRAM_ALERTS_CHAT_ID`
- [ ] Экспорт JSON в `n8n/workflows/`

**Проверка:** искусственное падение (недоступный OpenRouter) → алерт приходит.

## Этап 7. Production-топология

- [ ] `backend/Dockerfile` (uv, multi-stage), `bot/Dockerfile`
- [ ] `docker-compose.yml`: `n8n`, `fastapi-backend`, `postgres`, `bot`; сеть `backend-net`, без наружных портов БД и API; healthchecks; конфигурация через `.env` (ADR-0009)
- [ ] Импорт workflows в n8n production, перенос credentials через `N8N_ENCRYPTION_KEY`

**Проверка:** `docker compose up` на VPS, сквозной прогон заявки.

## Этап 8. Финальная проверка и документация

- [ ] Сквозной E2E: заявка от бота → скоринг → approve → onboarding
- [ ] Деградационные ветки: reject, дубликат, публичный email (`rejected_auto`), упавший enrichment, невалидный LLM JSON — лиды не теряются
- [ ] `n8n/README.md`: карты workflows, переменные, порядок импорта
- [ ] Сверка репозитория со структурой PRD §5

---

## Зависимости между этапами

- Этапы 0–1 → 2 → 4 (workflows требуют живой API и схему).
- Этап 3 можно вести параллельно с Этапом 4 после Этапа 2: webhook дёргается httpie-запросом, бот нужен только для полноценного клиентского входа.
- Этап 5 — после Этапа 4 (нужна карточка с кнопками). Этап 6 — в любой момент после Этапа 4.
- Этап 7 — в конце, когда все артефакты готовы.

## Критерии готовности

- Все pytest-тесты зелёные; эндпоинты отвечают по контрактам ADR-0004/0007/0010.
- Три workflow экспортированы в Git и воспроизводятся импортом.
- Сквозной прогон success-сценария и всех деградационных веток без потери лидов.
- В production-стеке сервисы видят друг друга по `backend-net`, БД и API не торчат наружу.
