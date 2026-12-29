# AGENTS.md

## n8n Workflows & Automation

For any task involving n8n workflows, nodes, expressions, or n8n MCP tools, always load the `using-n8n-skills-official` meta-skill first and follow its routing to select the specific capability skill before making changes.

## Project layout

- No root Python package. `backend/` (FastAPI + SQLAlchemy + Alembic) and `bot/` (aiogram v3) are separate uv projects, each with own `pyproject.toml`, `uv.lock`, `.venv`. Run every command from inside the package dir, not repo root.
- Python `>= 3.15` required in both packages.
- `n8n/workflows/*.json` — versioned exports of n8n workflows. After editing a workflow in n8n, re-export the JSON to this dir.
- `doc/spec/PRD.md` and `doc/adr/*.md` are loaded as OpenCode instructions via `opencode.jsonc` — don't restate their content in code comments or answers. ADRs are immutable: a new decision gets a new numbered file plus an index row in `doc/adr/README.md`.
- `doc/plan/implementation-plan.md` is the step checklist with verification logs; append the verification results there when completing a plan step.

## Environment

- Config lives in root `.env` (template: `.env.example`) and is NOT auto-loaded. Always run via `uv run --env-file ../.env <cmd>` from `backend/` or `bot/`.
- `BACKEND_API_KEY` is one shared secret: `X-API-Key` for n8n → FastAPI and for bot → n8n webhook (`N8N_WEBHOOK_URL`, webhook accepts only requests with this header).
- Dev infra: `docker compose -f docker-compose.dev.yml up -d` starts only postgres (`localhost:5432`) and n8n (`localhost:5678`). FastAPI and bot run natively.
- n8n inside Docker reaches native FastAPI at `http://docker.internal:<BACKEND_PORT>` (default 8000), not `localhost`.

## Commands (from package dir)

Backend:

```powershell
uv run --env-file ../.env uvicorn app.main:app --reload --port 8000  # dev server; port must match BACKEND_PORT in .env
uv run --env-file ../.env pytest -q
uv run ruff check .
uv run basedpyright
uv run --env-file ../.env alembic upgrade head
```

Bot:

```powershell
uv run --env-file ../.env pytest -q
uv run ruff check .
uv run basedpyright
uv run --env-file ../.env python -m app.main
```

## Gotchas

- Backend tests hit the real Postgres from `DATABASE_URL` — dev compose must be up. `tests/conftest.py` sets `BACKEND_API_KEY` itself and truncates the `leads` table around every test.
- Alembic reads the DB URL from `DATABASE_URL` env (`alembic/env.py`), not from `alembic.ini`. `alembic/versions` is excluded from ruff and basedpyright.
- Ruff: line length 88. `RUF001/002` ignored (Cyrillic UI strings confusable with Latin); backend also ignores `B008` (FastAPI `Depends` in defaults).
- Bot pytest uses `asyncio_mode = "auto"` — no `@pytest.mark.asyncio` needed.
- Lead statuses are a closed enum (`new`, `rejected_auto`, `pending_approval`, `approved`, `rejected`); `POST /api/v1/leads/{id}/decision` on a terminal status returns 409.
- `POST /api/v1/leads` is idempotent: duplicate email/domain returns `200` with `duplicate=true` (not 409).
