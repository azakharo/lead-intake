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

- [x] Webhook (заявки бота и внешние POST)
- [x] Backend-предпосылка: миграция Alembic на колонку `ai_rationale` + расширение Pydantic-схем `PATCH`/`GET` и тестов (PRD §4, ADR-0011)
- [x] Обновить тексты бота: подсказка шага «Задача» — попросить тип документов и объём в месяц (PRD §3, §1)
- [x] Code Node: нормализация (trim, lowerCase email), проверка публичных почтовых доменов (константа-список), извлечение домена (ADR-0003)
- [x] Ветка отсева: `POST /api/v1/leads` со статусом `rejected_auto`, вежливый ответ клиенту в Telegram
- [x] Основная ветка: `POST /api/v1/leads` → распознавание дубля по флагу, стоп ветки (ADR-0004)
- [x] Enrichment: HTTP Request к `https://<company_domain>`, извлечение `<title>`/`<meta description>` в Code Node, timeout + fail-soft fallback (ADR-0005)
- [x] OpenRouter: structured output JSON (`score`, `industry`, `summary`, `rationale`, `draft_proposal`) по rubric-критериям (ADR-0011), retry при невалидном JSON (ADR-0006); per-node retry на HTTP-нодах (ADR-0008)
- [x] `PATCH /api/v1/leads/{id}`, статус → `pending_approval`
- [x] Карточка менеджеру в `TELEGRAM_MANAGER_CHAT_ID` с inline-кнопками `[✅ Одобрить]` / `[❌ Отклонить]`; в карточке `score` + `rationale` (ADR-0011); `manager_message_id` сохраняется в БД (ADR-0007)
- [x] Экспорт JSON в `n8n/workflows/`

**Проверка:** тестовая заявка проходит весь путь до карточки менеджера; SPA-домен с пустыми тегами не ломает pipeline. — **Выполнено 29.12.2026:** Backend: миграция `0f8e5e940c75` добавила `leads.ai_rationale`; поле добавлено в `LeadUpdate`/`LeadRead`, `PATCH`/`GET` и тесты (`alembic upgrade head`, `alembic check`, `uv run --env-file ../.env pytest -q` — 22 passed). Bot: подсказка шага «Задача» просит тип документов и объём в месяц; `uv run pytest -q` — 27 passed, `ruff`/`basedpyright` — чисто. n8n: workflow `Lead Intake & Scoring` (id `6R9fn7zaNAmpqWPn`) с 4 группами (`Validation & Rejection`, `Dedup & Enrichment`, `AI Scoring`, `Manager Approval`); webhook `POST /webhook/lead-intake` отвечает 200 сразу. Ветка `rejected_auto` сохраняет лид и шлёт клиенту просьбу указать корпоративную почту; дубль по `duplicate=true` останавливает ветку; enrichment читает `<title>`/`<meta description>` с timeout 8 с и fail-soft; OpenRouter вызывается с rubric ADR-0011, `response_format: json_object` и повтором при невалидном JSON; карточка менеджеру содержит `score` + `rationale`, кнопки `approve:<lead_id>` / `reject:<lead_id>`, `manager_message_id` сохраняется через `PATCH`. Локально импортированы credentials `Telegram Bot Lead Intake`, `FastAPI Backend X-API-Key`, `OpenRouter API`; в `docker-compose.dev.yml` n8n получает `OPENROUTER_MODEL`, `TELEGRAM_MANAGER_CHAT_ID`, `TELEGRAM_ALERTS_CHAT_ID` и `N8N_BLOCK_ENV_ACCESS_IN_NODE=false`. Экспорт: `n8n/workflows/01-lead-intake-scoring.json`. Живой прогон: `anna@example.com` → `pending_approval`, `ai_score=84`, `ai_rationale`, `manager_message_id=17`, карточка пришла в Telegram; `gmail.com` → `rejected_auto` + ответ клиенту; повторный POST → дубль, ветка остановлена; недоступный сайт (DNS `EAI_AGAIN`) → `enrichment_data={}`, пайплайн продолжился; страница без `<meta description>` обработана без ошибок.

**Ревью и рефакторинг 29.12.2026 (после ревью по чек-листу n8n):** (1) Webhook `lead-intake` переведён на `headerAuth` — принимает заявки только с заголовком `X-API-Key` (`BACKEND_API_KEY`, credential `FastAPI Backend X-API-Key`); бот (`N8nClient`) шлёт тот же заголовок, `bot/tests` обновлены (27 passed). (2) Ручной retry-loop из двух HTTP-нод OpenRouter заменён на связку `chainLlm` (`Score Lead`) + `lmChatOpenRouter` (`OpenRouter Model`, `Scoring JSON Fixer`) + `outputParserStructured` (`Scoring Schema`, manual JSON Schema `score 1-100`, `autoFix: true`) — 9 нод → 5, диапазон и required-поля валидируются схемой, credential `OpenRouter account` (тип `openRouterApi`); группы переразбиты на 5 (`Validate Input`, `Dedup & Enrichment`, `AI Scoring`, `Rejection Branch`, `Manager Approval`). (3) Дубль `rejected_auto`-лида теперь тоже получает вежливый ответ клиенту (ноды `Is Rejected Duplicate?`/`Stop Duplicate Rejected Lead` удалены). Живой прогон после рефакторинга: без заголовка → 401; валидная заявка → `pending_approval`, `ai_score=78`, `manager_message_id=18`; недоступный домен → `enrichment_data={}`; gmail-заявка дважды → одна строка `rejected_auto` в БД, оба ответа доставлены. Отклонение от ADR-0003: заявки с невалидным email не сохраняются в БД (email — unique not-null, POST не пройдёт валидацию) — сохраняются только заявки с валидным email, включая публичные домены.

## Этап 5. n8n Workflow 2 — Manager Decision

- [x] Telegram Trigger на callback query
- [x] Code Node: парсинг `lead_id` и `action` из `callback_data`
- [x] `POST /api/v1/leads/{id}/decision`
- [x] Approve: приветствие клиенту в Telegram (через `telegram_user_id`), `editMessageText` карточки менеджера — кнопки прочь, статус `✅ Одобрено`
- [x] Reject: карточка `❌ Отклонено`, статус `rejected` в БД
- [x] Повторное нажатие → 409 от FastAPI, сообщение не меняется
- [x] Экспорт JSON в `n8n/workflows/`

**Проверка:** оба сценария вручную; повторный клик безопасен. — **Выполнено 30.12.2026:** workflow `Manager Decision & Onboarding` (id `WjXelSRIb7oO6xVu`, 16 нод, 4 группы: `Decision Intake`, `Backend Decision`, `Approve Onboarding`, `Rejection Outcome`). `Telegram Trigger` на `callback_query` → Code-парсинг `approve|reject:<uuid>` (невалидный callback уходит в `Ignore Foreign Callback`) → `Answer Callback Query` → `POST /api/v1/leads/{id}/decision` с `X-API-Key` (credential `FastAPI Backend X-API-Key`), `fullResponse + neverError`; `409` (повторный клик) останавливает ветку в `Stop Conflict Decision` без правки карточки; не-2xx бросает ошибку. Approve: `editMessageText` карточки менеджера без кнопок (`replyMarkup: none`) со статусом `✅ Одобрено`, затем при наличии `telegram_user_id` отправка клиенту приветствия с `draft_proposal` и `onboarding_api_key` (HTML, `onError: continueRegularOutput`); Reject: `editMessageText` со статусом `❌ Отклонено`. На Telegram-нодах правки/отправки включён per-node retry (3 попытки, 2 с). Живой прогон через `test_workflow` с payload `callback_query` (реальные вызовы Telegram API): approve `41808530-a5b6-4f25-8895-939caa81c694` (execution 23) → `status=approved`, `onboarding_api_key` выдан, карточка message 36 отредактирована (`✅ Одобрено`), клиенту отправлено сообщение 38 с КП и ключом; reject `b6add330-85b0-418a-b35f-8419491d0e56` (execution 24) → `status=rejected`, карточка message 37 отредактирована (`❌ Отклонено`), клиенту ничего не отправлено; повторный клик по одобренному лиду (execution 25) → HTTP `409` `Lead already has terminal status 'approved'`, `Decision Accepted?` false, `Edit Manager Card Approved` не выполнен; повторный клик по отклонённому (execution 26) → `409`, ветка остановлена. Экспорт: `n8n/workflows/02-manager-decision.json` (workflow опубликован, active). Примечание: локально `WEBHOOK_URL=http://localhost:5678` не является публичным HTTPS, поэтому n8n пишет `Workflow partially published; some triggers failed to activate` — Telegram Trigger заработает после публикации на VPS с HTTPS (Этап 7); проверка выполнена через ручной запуск с реальным payload callback query.

**Фикс 30.12.2026 (ADR-0012): разделение Telegram-ботов клиента и менеджера.** Long polling (aiogram) и webhook (Telegram Trigger) не могут работать на одном токене: активный webhook ломает `getUpdates` (`409 Conflict`). Введён менеджерский бот `TELEGRAM_MANAGER_BOT_TOKEN` (credential `Telegram Manager Bot`, id `JmKTHGvpFKAh9zdJ`): `setNodeCredential` на W1 `Send Manager Card` и W2 `Manager Callback Trigger` / `Answer Callback Query` / `Edit Manager Card Approved` / `Edit Manager Card Rejected`; оба workflow опубликованы (W1 activeVersionId `8d73f5a3-…`, W2 `49fab648-…`). Клиентские ноды (W1 `Send Corporate Email Request`, `Send Invalid Lead Reply`; W2 `Send Client Onboarding`) остались на `Telegram Bot Lead Intake` — `sendMessage`/`editMessageText` не конфликтуют с polling. `getWebhookInfo` обоих ботов: `url` пуст (webhook не установлен, клиентский polling цел). Живой прогон: заявка `adr0012@svoya-logistika.ru` → `pending_approval`, `ai_score=78`, `manager_message_id=19`; `test_workflow` execution 28 (approve, реальные вызовы Telegram API): `POST /decision` → 200, `status=approved`, `onboarding_api_key` выдан, `editMessageText` карточки 19 — `ok:true` от бота `@azakharo_bot` (Telegram правит только своё сообщение — подтверждает пару send/edit на одном credential). Экспорты обновлены в едином CLI-формате (`n8n export:workflow`): `01-lead-intake-scoring.json`, `02-manager-decision.json`. Документация: ADR-0012 + индекс, PRD §2/§6, `.env.example` (`TELEGRAM_MANAGER_BOT_TOKEN`).

## Этап 6. n8n Workflow 3 — Global Error Handler

- [x] Error Trigger (ADR-0008)
- [x] Code Node: workflow, упавшая нода, текст ошибки, execution URL
- [x] Алерт в `TELEGRAM_ALERTS_CHAT_ID`
- [x] Экспорт JSON в `n8n/workflows/`

**Проверка:** искусственное падение (недоступный OpenRouter) → алерт приходит. — **Выполнено 30.12.2026:** workflow `Global Error Handler` (id `KMkn1QWaNbV6Bp7t`, 3 ноды: `Error Trigger` → `Format Error Alert` → `Send Alert`, опубликован). Code-нода формирует HTML-отчёт: workflow (name + id), упавшая нода, текст ошибки, описание (если есть), время (Luxon), execution URL и ID; значения экранированы, длинные поля обрезаны. `Send Alert` отправляет сообщение в `TELEGRAM_ALERTS_CHAT_ID` через credential `Telegram Manager Bot` (per-node retry: 3 попытки, 2 с). В настройках W1 и W2 прописан `errorWorkflow=KMkn1QWaNbV6Bp7t` (оба переопубликованы). В локальном `.env` заполнен `TELEGRAM_ALERTS_CHAT_ID=691581787` (чат разработчика), контейнер n8n пересоздан. Проверка: временный webhook-workflow с нодой, бросающей `TEMP error-handler test: simulated OpenRouter outage` (имитация падения OpenRouter) → production execution 32 завершился ошибкой → error-workflow execution 33 успешен, `Send Alert` вернул `ok:true`, алерт с полями пришёл в Telegram (message_id 20, бот `@azakharo_bot`); временные workflow архивированы. Экспорт: `n8n/workflows/03-global-error-handler.json`; `01-lead-intake-scoring.json` и `02-manager-decision.json` переэкспортированы с `errorWorkflow`.

## Этап 7. Production-топология

- [x] `backend/Dockerfile` (uv, multi-stage), `bot/Dockerfile`
- [x] `docker-compose.yml`: `n8n`, `fastapi-backend`, `postgres`, `bot`; сеть `backend-net`, без наружных портов БД и API; healthchecks; конфигурация через `.env` (ADR-0009); терминация TLS — Caddy (ADR-0013)
- [x] Импорт workflows в n8n production, перенос credentials через `N8N_ENCRYPTION_KEY`
- [x] `.env.production` (секреты, в Git не входит) + `.env.production.example` (шаблон); `BACKEND_API_URL` в 4 HTTP-нодах W1/W2 переведён на `$env`-выражение (dev: `host.docker.internal`, prod: `fastapi-backend`)
- [x] Инструкция деплоя: `doc/deploy-production.md`; решение по размещению — ADR-0013

**Проверка:** `docker compose up` на VPS, сквозной прогон заявки. — **Локальная репетиция 30.12.2026** (VPS ещё не куплен): образы `lead_intake-backend`/`lead_intake-bot` собраны (uv, Python 3.15.3, multi-stage, non-root); `docker compose --env-file .env.production -f docker-compose.yml config -q` чисто; полный стек поднят отдельным compose-проектом (`-p lead_intake_prod`): все сервисы healthy, alembic-миграция применена автоматически при старте backend, бот в контейнере опрашивает Telegram без конфликтов (409 нет). Импорт в fresh n8n: 4 credentials (dev export, тот же `N8N_ENCRYPTION_KEY`) + 3 workflows (`n8n import:workflow`, `n8n update:workflow --active=true`). Сквозной прогон: заявка `prodtest10@prod-stack-test2-2026.ru` → `pending_approval`, `ai_score=62`, `manager_message_id=23`, карточка доставлена; URL-выражения `$env.BACKEND_API_URL` (`http://fastapi-backend:8000`) работают во всех нодах. Error Workflow в prod-стеке проверен реальным падением (транзиентный сбой VPN на host → `Score Lead` упал) — алерт доставлен в Telegram. Dev-экземпляр n8n: та же параметризация опубликована и проверена живыми прогонами W1 (score 68, PATCH, карточка) и W2 (approve → `approved`); JSON переэкспортированы в `n8n/workflows/` (diff — только 4 URL + метаданные версий). Осталось на VPS: домен + `N8N_DOMAIN`, публичный HTTPS, живой клик по inline-кнопке (Telegram Trigger активируется только там), сквозной прогон — по инструкции `doc/deploy-production.md`.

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
