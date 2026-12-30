# Архитектурные решения (ADR)

Журнал архитектурных решений проекта. Одна запись — одно решение. Записи иммутабльны: вместо правки принятой записи принимается новая, а старая получает статус `Superseded by ADR-NNNN`.

- Формат записи: **Status / Context / Decision / Consequences**.
- Документ дополняет `doc/spec/PRD.md`; функциональные требования и модели данных описаны в PRD и здесь не повторяются.

## Индекс

| №    | Решение                                                          | Статус   |
| ---- | ---------------------------------------------------------------- | -------- |
| 0001 | n8n — оркестратор, FastAPI — source of truth                     | Accepted |
| 0002 | Клиентский вход — отдельный бот на aiogram v3                    | Accepted |
| 0003 | Первичная валидация в n8n; `rejected_auto`-лиды сохраняются в БД | Accepted |
| 0004 | Дедупликация: unique constraint + идемпотентный POST             | Accepted |
| 0005 | Enrichment — парсинг сайта компании                              | Accepted |
| 0006 | LLM-скоринг — OpenRouter, structured output                      | Accepted |
| 0007 | Human-in-the-loop — inline-кнопки + `manager_message_id` в БД    | Accepted |
| 0008 | Обработка ошибок — Error Trigger + алерт-канал                   | Accepted |
| 0009 | Топология окружений — Docker + нативный uv в dev                 | Accepted |
| 0010 | Авторизация n8n → FastAPI — статический `X-API-Key`              | Accepted |
| 0011 | LLM-скоринг по явной rubric + `rationale` в ответе              | Accepted |
| 0012 | Manager-флоу — отдельный Telegram-бот                           | Accepted |
| 0013 | Production VPS — за пределами РФ                                 | Accepted |
