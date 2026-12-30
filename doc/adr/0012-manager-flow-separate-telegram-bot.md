# ADR-0012: Manager-флоу — отдельный Telegram-бот

**Status:** Accepted

**Context:** Workflow 2 (решение менеджера) использует Telegram Trigger, а он в n8n работает только через webhook: при публикации n8n вызывает `setWebhook`. Клиентский бот на aiogram (ADR-0002) использует long polling (`getUpdates`) на том же `TELEGRAM_BOT_TOKEN`. Telegram доставляет обновления одному боту только одним способом: при активном webhook `getUpdates` возвращает `409 Conflict`, приём заявок клиентским ботом останавливается. Локально конфликт скрыт: `WEBHOOK_URL=http://localhost:5678` не публичный HTTPS, `setWebhook` отклоняется, триггер не активируется. На VPS (Этап 7) конфликт стал бы реальным.

**Decision:** Второй бот (`TELEGRAM_MANAGER_BOT_TOKEN`) только для manager-канала. n8n credential `Telegram Manager Bot` привязывается к Telegram Trigger и всем нодам карточки менеджера: отправка карточки (Workflow 1), `answerCallbackQuery` и `editMessageText` (Workflow 2). Клиентский бот остаётся единоличным владельцем long polling на `TELEGRAM_BOT_TOKEN`; ноды отправки сообщений клиенту (rejection-ответы в Workflow 1, онбординг в Workflow 2) остаются на клиентском credential — `sendMessage`/`editMessageText` не конфликтуют с `getUpdates`, способ доставки не меняют.

**Consequences:**

- (+) Telegram Trigger сохраняется (учебная цель PRD §1); клиентский polling не ломается.
- (+) Разделение из ADR-0002 доведено до конца: клиентский и manager-потоки не влияют друг на друга; падение клиентского бота не блокирует решения менеджера.
- (−) Второй бот: создание через BotFather, отдельный credential; менеджер должен начать диалог с менеджерским ботом (`/start`), иначе бот не сможет писать в его чат.
- (−) `editMessageText` требует того же бота, что отправил сообщение: credential send/edit-пар меняются только согласованно.
- Локально Telegram Trigger по-прежнему не активен до публикации на VPS с публичным HTTPS (Этап 7); проверка Workflow 2 — ручным запуском с payload callback query.
