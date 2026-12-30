# ADR-0013: Production VPS — за пределами РФ

**Status:** Accepted

**Context:** `api.telegram.org` и `openrouter.ai` недоступны с IP-адресов РФ. В dev это обходится системным VPN на host-машине (Docker Desktop NAT-ит исходящий трафик контейнеров через host). Для production требовалось выбрать топологию: VPS в РФ с исходящим прокси для заблокированных сервисов (n8n поддерживает `HTTP_PROXY`/`HTTPS_PROXY`/`NO_PROXY`, aiogram — `AiohttpSession(proxy=...)`), туннель WireGuard уровня host или VPS за рубежом.

**Decision:** Production VPS размещается за пределами РФ (зона без блокировок Telegram/OpenRouter). Все исходящие вызовы (`api.telegram.org`, `openrouter.ai`, сайты компаний для enrichment) идут напрямую, без прокси — конфигурация приложений не меняется по сравнению с dev, кроме env-переменных топологии (`BACKEND_API_URL`, `WEBHOOK_URL`, `N8N_WEBHOOK_URL`, `DATABASE_URL`). Терминация TLS для публичного HTTPS (требование Telegram Trigger, ADR-0012) — Caddy в том же compose-стеке. Прокси-вариант отклонён: прокси стал бы единой точкой отказа, через которую идут в том числе алерты Error Workflow (ADR-0008).

**Consequences:**

- (+) Нулевые изменения кода и workflows; env-переменные — единственная разница между dev и prod (ADR-0009).
- (+) Нет SPOF-прокси: алерты Error Workflow не зависят от дополнительного сетевого узла.
- (−) Оплата зарубежного хостинга из РФ (зарубежная карта/крипта) и учёт локализации данных, если проект станет боевым B2B-продуктом для РФ.
- (−) Локальная проверка Telegram Trigger невозможна до появления домена и публичного HTTPS на VPS; на dev-машине Workflow 2 проверяется ручным запуском с payload callback query.
