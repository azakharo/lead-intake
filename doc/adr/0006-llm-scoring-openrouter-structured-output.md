# ADR-0006: LLM-скоринг — OpenRouter, structured output

**Status:** Accepted

**Context:** Нужны `score` (1–100), `industry`, `summary` и черновик КП в строгом JSON. OpenRouter совместим с OpenAI API.

**Decision:** Вызов OpenRouter Chat Completions с требованием JSON-ответа (structured output). Ответ валидируется Pydantic-схемой; при невалидном JSON — повторная попытка, затем срабатывает Error Workflow (ADR-0008). Модель задаётся `OPENROUTER_MODEL` из `.env`.

**Consequences:**

- (+) Строгий JSON упрощает `PATCH /api/v1/leads/{id}`.
- (−) LLM может нарушить схему — нужен retry и ручной сценарий восстановления (лид остаётся в БД, добивается через повторный запуск ветки скоринга).
