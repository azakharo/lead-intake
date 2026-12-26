# ADR-0007: Human-in-the-loop — inline-кнопки + `manager_message_id` в БД

**Status:** Accepted

**Context:** Менеджер одобряет/отклоняет лид до онбординга. После решения нужно отредактировать исходную карточку: убрать кнопки, поставить статус.

**Decision:** Карточка лида с inline-кнопками отправляется в `TELEGRAM_MANAGER_CHAT_ID`; `callback_data` содержит `lead_id` и `action`. Telegram Trigger (Workflow 2) принимает callback, вызывает `POST /api/v1/leads/{id}/decision`, затем редактирует исходное сообщение через `editMessageText`. Для этого в таблицу `leads` добавляется поле `manager_message_id` (BigInt, nullable): FastAPI сохраняет его после отправки карточки, Workflow 2 читает из `GET /api/v1/leads/{id}`. Конкурентные нажатия защищены статусной моделью FastAPI: decision по лиду в терминальном статусе (`approved`/`rejected`) возвращает ошибку конфликта.

**Consequences:**

- (+) Схема проста и наглядна; повторные нажатия безопасны.
- (−) Схема `leads` в PRD расширяется на одно поле (`manager_message_id`).
- (−) Если сообщение менеджера не отредактировалось (Telegram недоступен), статус в БД и в чате временно расходятся — расхождение фиксирует Error Workflow, устраняется вручную.
