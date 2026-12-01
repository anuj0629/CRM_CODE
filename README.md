# StoreLink CRM

A CRM for WooCommerce stores, built for the **Kilowott Freshers Hack-AI-thon** (CRM System Integration challenge).

StoreLink CRM gives a small team **one view of every customer**: their orders, every conversation, follow-ups, and
what to do next. It syncs customers and orders from the **WooCommerce REST API v3** and records communications.
An **AI follow-up agent** proposes actions, and a person approves each one before anything changes.

> Runs out of the box in **demo mode**. A synthetic WooCommerce store is built in and clearly labelled in the UI,
> so no store or API key is needed. To connect a real store or Claude, set the relevant values in `.env`.

## Quick start (Windows 10/11)

```bat
setup.cmd     :: one time: portable Node.js + Python, dependencies, database, demo import (safe to re-run)
start.cmd     :: starts the backend and frontend, then open http://localhost:5173
test.cmd      :: linters + all tests   (test.cmd -E2E adds the Playwright browser tests)
```

`setup.cmd` downloads Node.js and Python into `.tools\` from their official sources, checks their published
checksums, and installs nothing system-wide. It creates `.env` with random secrets and prints the admin and staff
sign-in accounts (they're also in `.env`).

| Mode | Command | URL |
|---|---|---|
| Development | `start.cmd` | http://localhost:5173 |
| Production-style (one port) | `powershell -ExecutionPolicy Bypass -File scripts\start-prod.ps1` | http://127.0.0.1:8000 |
| API docs (Swagger) | (either mode) | `/api/docs` |
| Database backup | `powershell -ExecutionPolicy Bypass -File scripts\backup-db.ps1` | `database\backups\` |
| Accounts and passwords | `powershell -ExecutionPolicy Bypass -File scripts\manage-users.ps1 list` (also `add`, `set-password`, `set-role`, `deactivate`, `activate`) | |

## Configuration (`.env`)

Copy `.env.example` to `.env` (setup does this). The main settings:

| Variable | Default | Purpose |
|---|---|---|
| `WOO_MODE` | `demo` | `live` connects your store via `WOO_STORE_URL` (HTTPS), `WOO_CONSUMER_KEY`, `WOO_CONSUMER_SECRET` |
| `WOO_WEBHOOK_SECRET` | empty | Secret shared with WooCommerce webhooks (HMAC-SHA256 verification) |
| `ANTHROPIC_API_KEY` | empty | Optional Claude key. Empty = free, rules-based mode, always labelled as not AI |
| `DATABASE_URL` | SQLite `database/crm.db` | PostgreSQL also works |

**Never commit `.env`.** It's in `.gitignore`.

## Features

- **Dashboard:** real metrics, a 30-day revenue chart, lifecycle segments, recent orders and activity, follow-ups,
  sync status.
- **Customers:** search, filters, sorting, segments, tags, timeline, validation, duplicate detection and merge.
  Fields owned by WooCommerce are locked.
- **Orders:** a read-only copy of WooCommerce orders, with filters, detail view and line items.
- **Communications and follow-ups:** record calls, e-mails and notes, save drafts, schedule tasks, and post an
  order note to WooCommerce after confirmation (recorded as "posted" or "simulated", never "sent").
- **WooCommerce sync:** full import, incremental orders (`modified_after`), guest-order linking, idempotent
  upserts, per-record error isolation, a signed-webhook receiver that re-fetches each record, and job history.
- **AI:** a Customer Insight Brief (structured output) and a Follow-up Agent (read-only and propose-only tools,
  human approval, tool-call log).
- **Security:** Argon2 passwords, HttpOnly cookie sessions, admin and staff roles, CSRF header check, CORS
  allow-list, log redaction, and an audit log.

## Project structure

```
backend/            FastAPI app (Python 3.14): api/v1 → services → domain; models, integrations/woocommerce, ai
  tests/            pytest: unit + integration (161 tests, 95% coverage)
frontend/           React 19 + TypeScript + Vite + Tailwind
  tests/            Vitest unit tests, Playwright e2e tests, MSW mocks
database/
  migrations/       Alembic migrations
  seed/             synthetic demo-store generator + WooCommerce-shaped fixtures
scripts/            setup, start, test, backup, env (PowerShell)
setup.cmd · start.cmd · test.cmd · .env.example
```

## Tech stack

FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic · httpx · Anthropic SDK · SQLite. React 19 · TypeScript 6 · Vite 8 ·
Tailwind 4 · TanStack Query · React Router · Zod. pytest + respx · Vitest + Testing Library + MSW · Playwright.
Exact versions are pinned in `backend/requirements*.txt` and `frontend/package-lock.json`.

## Tests

```bat
test.cmd -E2E
```
The latest run passed everything: ruff and ESLint clean, `tsc` with 0 errors, **161 backend tests (95% coverage),
21 frontend tests and 7 end-to-end tests**.

## Limitations

- The live WooCommerce and Claude connections are built and tested against mocked responses, but they haven't
  been run against a real store or a real API key yet.
- The CRM doesn't send e-mail. It records communications, and WooCommerce order notes are its only write-back.
- There's no hosted deployment. The project ships a one-port production run.

The full documentation (architecture, API reference, security, testing, setup and migration guides, and the
implementation plan) is maintained separately from this repository.
