# Telegram-бот (aiogram v3)

Клиентский вход заявок: long polling, FSM-диалог (Имя → Рабочий Email → Компания → Описание), отправка заявки в n8n webhook с retry. См. ADR-0002, ADR-0008, ADR-0009.

## Запуск в dev

Из корня репозитория (переменные берутся из `.env`):

```powershell
cd bot
uv run --env-file ../.env python -m app.main
```

Обязательные переменные окружения:

- `TELEGRAM_BOT_TOKEN` — токен бота от BotFather.
- `N8N_WEBHOOK_URL` — обязательный URL webhook Workflow 1 (например, `http://localhost:5678/webhook/lead-intake`).
- `WEBHOOK_TIMEOUT_SECONDS` — таймаут запроса (по умолчанию `10`).
- `WEBHOOK_MAX_ATTEMPTS` — число попыток доставки (по умолчанию `3`).
- `WEBHOOK_RETRY_BACKOFF_SECONDS` — базовая пауза перед повтором, растёт экспоненциально (по умолчанию `1`).

## Контракт webhook

`POST N8N_WEBHOOK_URL` с JSON:

```json
{
  "contact_name": "Ivan Petrov",
  "email": "ivan@acme.io",
  "company_name": "Acme LLC",
  "raw_request": "Нужна автоматизация обработки B2B-заявок",
  "telegram_user_id": 123456789
}
```

Поля совпадают с `LeadCreate` backend API. Ответ `2xx` — заявка принята. Сетевые ошибки и `5xx` повторяются с экспоненциальной паузой; `4xx` не повторяются. После исчерпания попыток бот показывает кнопку `Повторить отправку`, данные заявки остаются в FSM.

Валидация в боте — только формат и длина полей. Проверка публичных почтовых доменов и нормализация выполняются в n8n Code Node (ADR-0003).

## Проверки

```powershell
cd bot
uv run pytest -q
uv run ruff check .
uv run basedpyright
```
