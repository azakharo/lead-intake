# ADR-0008: Обработка ошибок — Error Trigger + алерт-канал

**Status:** Accepted

**Context:** Пайплайн зависит от внешних сервисов: OpenRouter, FastAPI, сайты компаний, Telegram.

**Decision:** Единый Error Workflow (Workflow 3) ловит падения Workflow 1 и 2 через Error Trigger, формирует отчёт (workflow, нода, текст ошибки, execution URL) и отправляет его в `TELEGRAM_ALERTS_CHAT_ID`. Для сетевых вызовов настраивается per-node retry в n8n (HTTP Request, OpenRouter). Бот на aiogram повторяет отправку заявки при недоступности n8n webhook. Лид, застрявший без скоринга, не теряется: он остаётся в БД, его находит запрос по статусу `new`/`pending_approval` и обрабатывает вручную.

**Consequences:**

- (+) Единая точка наблюдения за сбоями.
- (−) Автовосстановления нет — восстановление ручное (приемлемо для учебного проекта).
