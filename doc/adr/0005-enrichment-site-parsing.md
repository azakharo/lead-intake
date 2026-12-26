# ADR-0005: Enrichment — парсинг сайта компании

**Status:** Accepted

**Context:** PRD допускал парсинг `<title>`/`<meta description>` главной страницы домена либо бесплатные enrichment API.

**Decision:** Enrichment — HTTP Request к `https://<company_domain>` с извлечением `<title>` и `<meta name="description">` в Code Node. Результат сохраняется в `enrichment_data` (JSONB). Внешние enrichment API — опциональный второй этап, не блокирующий пайплайн (fail-soft).

**Consequences:**

- (+) Нет затрат и лишних внешних зависимостей.
- (−) Качество данных ограничено тем, что компания публикует о себе; SPA-сайты без SSR могут отдать пустые теги.
- Обязательны timeout на HTTP Request и fallback: при недоступном сайте пайплайн продолжает работу с данными заявки (`enrichment_data` пустой), LLM-скоринг выполняется по контексту заявки.
