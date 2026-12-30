# PRD: B2B Lead Intake & Onboarding Automation System

## 1. Обзор проекта

**Цель проекта:** Разработка отказоустойчивой системы автоматизации приёма, обогащения, скоринга и онбординга B2B-лидов.

**Продукт:** OCR-платформа (условное название — DocuParse) — API для автоматического распознавания первичных документов (счета, акты, накладные) и загрузки результатов в учётные системы. Доступ к API — по заявке (gated trial): тестовый API-ключ выдаётся после одобрения заявки менеджером. Целевые клиенты — компании с регулярным потоком входящих документов: бухгалтерские аутсорсеры, логистические компании, оптовый ритейл.

**Пример заявки:** «Анна, anna@svoya-logistika.ru, ООО „Своя логистика“, хотим автоматически распознавать накладные от перевозчиков, примерно 400 документов в месяц, выгрузка в 1С».

**Бизнес-задача:** Исключить ручную первичную обработку заявок, отсеивать нецелевой трафик (бесплатные почтовые домены, спам), автоматически обогащать данные о компании, оценивать потенциал сделки с помощью LLM по явным критериям (rubric — ADR-011) и обеспечивать быстрое согласование менеджером (Human-in-the-loop) через Telegram.
**Учебная цель:** Освоение архитектуры `n8n` (Sub-workflows, Code nodes, Error handling, Wait/Resume, Telegram Trigger) в связке с микросервисной архитектурой на базе `FastAPI` и `PostgreSQL`.

---

## 2. Архитектура и технологический стек

### Компоненты системы

1. **n8n (Orchestrator):** Ядро бизнес-логики и интеграций. Управляет потоками данных, вызывает внешние API, выполняет кастомную логику в Code nodes и взаимодействует с менеджером.
2. **Backend API (FastAPI + Python):** REST API сервис, выступающий источником истины (Source of Truth). Отвечает за валидацию схем (Pydantic), хранение данных в БД, идемпотентность операций и управление статусами лидов.
3. **Database (PostgreSQL):** Хранение профилей компаний, лидов, истории скоринга и логов статусов.
4. **Telegram-боты (Client & Manager UI):**
   - _Клиентский бот_ (`TELEGRAM_BOT_TOKEN`): приём входящих заявок от потенциальных клиентов — long polling, бот на `aiogram v3` (FSM-диалог, отправка заявки в n8n webhook) — см. ADR-002.
   - _Менеджерский бот_ (`TELEGRAM_MANAGER_BOT_TOKEN`): карточки обогащённых лидов с inline-кнопками (`Approve` / `Reject`) и Telegram Trigger в n8n — см. ADR-012. Отдельный бот нужен потому, что Telegram доставляет обновления одному боту только одним способом: webhook (Telegram Trigger) и long polling (aiogram) взаимоисключающие.
5. **LLM Provider (OpenRouter):** Анализ данных компании, скоринг по явной rubric (оценка от 1 до 100 с обоснованием — ADR-011) и генерация персонализированного коммерческого предложения (КП).

### Топология окружений

- **Local Development (Windows 10 Pro):**
  - `n8n` и `PostgreSQL` запущены в **Docker Desktop**.
  - `FastAPI` (и опционально скрипт бота) запускаются **нативно** в Windows через `uv` / `.venv` (для быстрого hot-reload и дебага).
  - Связь из Docker-контейнера `n8n` к локальному `FastAPI` осуществляется через `http://docker.internal:<PORT>`.
  - Telegram работает через **Long Polling** (не требует белого IP или туннелей типа ngrok при локальной разработке).
- **Production (VPS):**
  - Полная контейнеризация всех сервисов (`n8n`, `fastapi-backend`, `postgres`, `bot`) через единый `docker-compose.yml`.
  - Конфигурация строго через переменные окружения (`.env`).
  - Внутренняя Docker-сеть (`backend-net`) для взаимодействия между `n8n`, `FastAPI` и `PostgreSQL` без выставления портов БД и API наружу.

---

## 3. Функциональные требования

### Workflow 1: Lead Intake & Scoring (Основной пайплайн)

1. **Триггер (Приём заявки):**
   - Пользователь отправляет заявку в Telegram-бота (формат: Имя, Рабочий Email, Название компании, Задача — какие документы клиент хочет распознавать и в каком объёме в месяц) ИЛИ поступает POST-запрос на Webhook в n8n.
2. **Валидация и очистка (n8n Code Node - JS/Python):**
   - Нормализация строковых полей (trim, lowerCase для email).
   - Проверка email на принадлежность к публичным почтовым сервисам (`gmail.com`, `yandex.ru`, `mail.ru`, `outlook.com` и др.).
   - Извлечение корпоративного домена из email (например, `ivan@acme.io` -> `acme.io`).
   - _Ветвление:_ Если email публичный или некорректный — лид маркируется как `low_priority / rejected_auto`, пользователю отправляется вежливый ответ с просьбой указать корпоративную почту.
3. **Проверка на дубликаты и сохранение черновика (HTTP Request -> FastAPI):**
   - Запрос `POST /api/v1/leads` в FastAPI.
   - Если лид с таким `email` или `domain` уже существует в PostgreSQL — возвращается существующий ID, пайплайн останавливается (защита от дублей).
4. **Обогащение данных (Enrichment - Sub-workflow / HTTP + Code Node):**
   - Получение метаданных по домену компании (например, парсинг `<title>` и `<meta description>` главной страницы сайта компании через HTTP Request + HTML Extract / Code Node, либо обращение к бесплатным API обогащения).
   - Очистка и структурирование полученного текста в Code Node.
   - Роль данных: контекст индустрии клиента — вспомогательный сигнал для скоринга, не заменяет текст заявки. Fail-soft: недоступный сайт не останавливает пайплайн (ADR-005).
5. **AI-скоринг и генерация КП (OpenRouter API):**
   - Отправка собранного контекста (запрос клиента + информация с сайта компании) в LLM через OpenRouter (совместимый с OpenAI API формат).
   - Промпт скоринга строится по явной rubric (ADR-011): fit (есть ли у клиента поток первичных документов), заявленный объём документов, индустрия, зрелость запроса.
   - Требование **Structured Output (JSON)**: модель должна вернуть строгий JSON с полями:
     - `score` (int, 1-100)
     - `industry` (string)
     - `summary` (string, краткая суть задачи)
     - `rationale` (string, обоснование оценки по критериям rubric)
     - `draft_proposal` (string, черновик приветственного письма/КП с рекомендацией тарифа под заявленный объём)
6. **Обновление данных в БД (HTTP Request -> FastAPI):**
   - Запрос `PATCH /api/v1/leads/{id}` с результатами скоринга, индустрией, обоснованием и текстом КП. Статус меняется на `pending_approval`.
7. **Уведомление менеджера (Human-in-the-loop):**
   - Отправка сообщения в Telegram-чат менеджера с карточкой лида (Компания, Домен, Score + обоснование, Выжимка, Черновик КП) и inline-кнопками: `[✅ Одобрить]` и `[❌ Отклонить]`.

### Workflow 2: Manager Decision & Onboarding (Обработка решения)

1. **Триггер:** Нажатие inline-кнопки менеджером в Telegram (`Callback Query`).
2. **Парсинг действия (Code Node):** Извлечение `lead_id` и `action` (`approve` / `reject`) из `callback_data`.
3. **Обновление статуса (HTTP Request -> FastAPI):**
   - Вызов `POST /api/v1/leads/{id}/decision`.
4. **Действия при `approve`:**
   - Генерация тестового API-ключа в FastAPI (провижининг trial-доступа к OCR API).
   - Отправка клиенту в Telegram финального сообщения с приветствием, тестовым API-ключом и черновиком КП.
   - Редактирование исходного сообщения у менеджера (убираем кнопки, ставим статус `✅ Одобрено`).
5. **Действия при `reject`:**
   - Фиксация статуса `rejected` в БД.
   - Редактирование сообщения у менеджера (`❌ Отклонено`).

### Workflow 3: Global Error Handler (Обработка сбоев)

1. **Триггер:** `Error Trigger` в n8n (срабатывает при падении любой ноды в Workflow 1 или 2, например, таймаут OpenRouter или недоступность FastAPI).
2. **Форматирование отчёта (Code Node):** Извлечение имени workflow, названия упавшей ноды, текста ошибки и URL execution.
3. **Алерт:** Отправка технического уведомления в отдельный Telegram-канал/чат для разработчика.

---

## 4. Требования к Backend API (FastAPI)

### Модели данных (PostgreSQL)

- **Таблица `leads`:**
  - `id`: UUID (Primary Key)
  - `telegram_user_id`: BigInt (Nullable, для обратной связи с клиентом)
  - `manager_message_id`: BigInt (Nullable, ID сообщения с карточкой лида в чате менеджера — для редактирования после решения, см. ADR-007)
  - `contact_name`: String
  - `email`: String (Unique, Indexed)
  - `company_name`: String
  - `company_domain`: String (Indexed)
  - `raw_request`: Text
  - `enrichment_data`: JSONB (данные с сайта/API)
  - `ai_score`: Integer (Nullable)
  - `ai_summary`: Text (Nullable)
  - `ai_rationale`: Text (Nullable, обоснование оценки по rubric — ADR-011)
  - `draft_proposal`: Text (Nullable)
  - `status`: Enum (`new`, `rejected_auto`, `pending_approval`, `approved`, `rejected`)
  - `created_at`: Timestamp (UTC)
  - `updated_at`: Timestamp (UTC)

### Эндпоинты

- `GET /health` — проверка работоспособности сервиса и подключения к БД (для Docker healthcheck).
- `POST /api/v1/leads` — создание нового лида (с проверкой на дубликат по email).
- `PATCH /api/v1/leads/{lead_id}` — сохранение результатов обогащения и AI-скоринга.
- `POST /api/v1/leads/{lead_id}/decision` — фиксация решения менеджера (`approve`/`reject`) и генерация данных онбординга.
- `GET /api/v1/leads/{lead_id}` — получение полной информации по лиду.

### Безопасность

- Авторизация запросов от n8n к FastAPI через статический заголовок `X-API-Key` (сверяется с `BACKEND_API_KEY` из `.env`).

---

## 5. Нефункциональные требования и DevOps

### Структура репозитория

```text
lead_intake/
├── backend/                  # FastAPI приложение
│   ├── app/
│   │   ├── api/              # Роутеры FastAPI
│   │   ├── core/             # Config (pydantic-settings), security
│   │   ├── db/               # SQLAlchemy/SQLModel + Alembic миграции
│   │   └── main.py
│   ├── Dockerfile
│   ├── pyproject.toml
│   └── uv.lock
├── bot/                      # Telegram-бот на aiogram v3 (клиентский приём заявок)
├── n8n/                      # Экспортированные JSON-файлы workflows для версионирования в Git
│   ├── workflows/
│   └── README.md
├── docker-compose.yml        # Production сборка (все сервисы)
├── docker-compose.dev.yml    # Local dev (только Postgres и n8n)
├── .env.example              # Шаблон переменных окружения
├── doc/
│   ├── spec/
│   │   └── PRD.md
│   └── adr/                  # Журнал архитектурных решений, одна запись на файл (0001-….md)
```

## 6. Переменные окружения (.env.example)

- POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, DATABASE_URL
- BACKEND_API_KEY — секретный ключ для связи n8n -> FastAPI
- N8N_ENCRYPTION_KEY — ключ шифрования credentials в n8n (обязателен для переносимости на VPS)
- N8N_BASIC_AUTH_ACTIVE, N8N_BASIC_AUTH_USER, N8N_BASIC_AUTH_PASSWORD
- OPENROUTER_API_KEY, OPENROUTER_MODEL
- TELEGRAM_BOT_TOKEN, TELEGRAM_MANAGER_BOT_TOKEN, TELEGRAM_MANAGER_CHAT_ID, TELEGRAM_ALERTS_CHAT_ID
