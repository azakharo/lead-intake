# Инструкция деплоя на production (VPS)

Раннер по развёртыванию полного стека: `n8n` + `fastapi-backend` + `postgres` + `bot` + `caddy` через `docker-compose.yml`. Топология — ADR-0009, размещение VPS за пределами РФ — ADR-0013, разделение Telegram-ботов — ADR-0012, структура репозитория — PRD §5.

## 1. Предпосылки

- **VPS за пределами РФ** (ADR-0013): 2 vCPU / 2–4 GB RAM, Docker Engine + compose plugin, порты `80`/`443` открыты в firewall (БД и API наружу не публикуются).
- **Домен** с A-записью → IP адрес VPS. Caddy выпустит TLS-сертификат автоматически (ACME).
- Переменные окружения — по шаблону `.env.production.example`. Ключевые отличия от dev:
  - `DATABASE_URL` — хост сервиса: `postgresql://…@postgres:5432/lead_intake`;
  - `BACKEND_API_URL=http://fastapi-backend:8000` (в выражениях workflows читается как `$env.BACKEND_API_URL`);
  - `N8N_DOMAIN=<домен>`, `WEBHOOK_URL=https://<домен>` — Telegram Trigger активируется только с публичного HTTPS (замечание из Этапа 5);
  - `N8N_WEBHOOK_URL=http://n8n:5678/webhook/lead-intake` — бот ходит на webhook по внутренней сети `backend-net`;
  - `N8N_ENCRYPTION_KEY` — **тот же, что в dev**, если credentials переносятся экспортом (шаг 4); иначе любой новый, но credentials вводятся вручную.
  - `TELEGRAM_MANAGER_BOT_TOKEN` в файл не входит: токен живёт только в n8n credential (ADR-0012).

## 2. Запуск

```bash
git clone <repo> && cd lead_intake
cp .env.production.example .env.production   # заполнить значениями
docker compose --env-file .env.production -f docker-compose.yml up -d --build
```

Что происходит при старте:

- `fastapi-backend`: сначала `alembic upgrade head` (миграции применяются автоматически при каждом старте, идемпотентно), затем `uvicorn` на `:8000` внутри `backend-net`.
- `n8n`: поднимается после healthy-статуса `fastapi-backend`; editor и webhooks — через Caddy на `https://<домен>`. Порт `5678` опубликован только на `127.0.0.1` хоста — доступ к editor без домена возможен по SSH-туннелю: `ssh -L 5678:127.0.0.1:5678 <user>@<vps>`.
- `bot`: long polling клиентского бота (ADR-0002); retry при недоступности n8n webhook уже встроен (ADR-0008).

Проверка: `docker compose --env-file .env.production -f docker-compose.yml ps` — все сервисы `healthy`/`up`; `https://<домен>` открывает n8n.

## 3. Первый вход в n8n

Fresh-инстанс потребует создать owner-аккаунт (setup wizard) при первом открытии editor.

## 4. Импорт workflows и credentials

Экспортированные JSON лежат в `n8n/workflows/` (01 — Lead Intake & Scoring, 02 — Manager Decision, 03 — Global Error Handler; в JSON W1/W2 уже прописан `errorWorkflow`).

```bash
# скопировать экспорты в контейнер и импортировать
docker cp n8n/workflows/01-lead-intake-scoring.json  <n8n-контейнер>:/tmp/w1.json
docker cp n8n/workflows/02-manager-decision.json      <n8n-контейнер>:/tmp/w2.json
docker cp n8n/workflows/03-global-error-handler.json <n8n-контейнер>:/tmp/w3.json
docker compose --env-file .env.production -f docker-compose.yml exec n8n \
  sh -c "n8n import:workflow --input=/tmp/w1.json && n8n import:workflow --input=/tmp/w2.json && n8n import:workflow --input=/tmp/w3.json"
```

Credentials — один из двух способов:

- **Экспортом из dev** (требует одинаковый `N8N_ENCRYPTION_KEY`): на dev-машине `n8n export:credentials --all --output=creds.json` (в контейнере dev-n8n), скопировать файл на VPS, `docker cp` в контейнер, `n8n import:credentials --input=creds.json`. Секреты в файле зашифрованы ключом.
- **Вручную** в UI editor (без переноса зашифрованных секретов): `OpenRouter account` (тип OpenRouter API), `Telegram Bot Lead Intake` и `Telegram Manager Bot` (Telegram API), `FastAPI Backend X-API-Key` (Header Auth, имя заголовка `X-API-Key`).

Активация:

```bash
docker compose --env-file .env.production -f docker-compose.yml exec n8n \
  sh -c "n8n update:workflow --id=6R9fn7zaNAmpqWPn --active=true \
      && n8n update:workflow --id=WjXelSRIb7oO6xVu --active=true \
      && n8n update:workflow --id=KMkn1QWaNbV6Bp7t --active=true"
```

При активации W2 n8n вызывает `setWebhook` для менеджерского бота — теперь с публичным HTTPS он сработает (локально в dev это было невозможно).

## 5. Telegram-подготовка

- Менеджер должен отправить `/start` менеджерскому боту (ADR-0012) — иначе бот не сможет писать в его чат.
- `TELEGRAM_MANAGER_CHAT_ID` и `TELEGRAM_ALERTS_CHAT_ID` должны указывать на чаты, где боты уже стартованы.
- Проверка: у менеджерского бота webhook установлен (`getWebhookInfo` показывает URL `https://<домен>/webhook/…`), у клиентского — пуст (long polling).

## 6. Сквозная проверка

1. Заявка через клиентского бота в Telegram (FSM: имя → email → компания → задача).
2. Карточка лида со `score`/`rationale` приходит менеджеру, кнопки `[✅ Одобрить]` / `[❌ Отклонить]` кликабельны (проверка Telegram Trigger).
3. Клик approve → карточка меняется на `✅ Одобрено`, клиенту уходит onboarding с тестовым API-ключом, в БД статус `approved`.
4. Дубликат заявки (тот же email) останавливает ветку; публичный email (`gmail.com`) → `rejected_auto`.
5. Алерты: любая упавшая нода W1/W2 шлёт отчёт в `TELEGRAM_ALERTS_CHAT_ID` (Workflow 3 уже связан через `errorWorkflow` в настройках W1/W2).

## 7. Наблюдение и обслуживание

- Логи: `docker compose --env-file .env.production -f docker-compose.yml logs -f <service>`.
- Исполнения n8n: editor → Executions; падения также приходят алертом (ADR-0008).
- Бэкап БД: `docker compose … exec postgres pg_dump -U $POSTGRES_USER lead_intake > backup.sql` (по cron).
- Обновление: `git pull && docker compose --env-file .env.production -f docker-compose.yml up -d --build`; volume `postgres_data` сохраняется.

## 8. Локальная репетиция (Windows + Docker Desktop)

Проведена 30.12.2026 перед первым деплоем. Отличия от VPS: `N8N_DOMAIN` — плейсхолдер (Caddy без реального домена не выпустит сертификат — не влияет на внутренние потоки), Telegram Trigger не активен (проверка W2 — ручным запуском с payload callback query). Запуск — **обязательно отдельным compose-проектом**, иначе prod-стек переиспользует контейнеры/тома dev-стека (одинаковый project name `lead_intake`):

```powershell
docker compose -p lead_intake_prod --env-file .env.production -f docker-compose.yml up -d --build
# …импорт и проверки как выше (webhook доступен на http://127.0.0.1:5678/webhook/lead-intake)
docker compose -p lead_intake_prod --env-file .env.production -f docker-compose.yml down
```

## Известные ограничения

- Локально Telegram Trigger проверить нельзя — только на VPS с публичным HTTPS (ADR-0012).
- Блокировки РФ не влияют на VPS (ADR-0013), но dev-машине по-прежнему нужен VPN; при его переключении/сбоях контейнерные вызовы OpenRouter/Telegram падают транзиентно — лид при этом не теряется (остаётся в БД со статусом `new`, ADR-0008).
