# AUK Student Life Request & Follow-Up System

University demo prototype (target April 2027) for recording unresolved student inquiries, assigning responsibility, tracking progress and follow-ups, and supporting management reporting.

**Milestone 0, Phase A is foundation only.** This repository contains a local React shell and a FastAPI service with a SQLite connectivity check. It does not implement tickets, assignment, follow-ups, roles, or authentication. All labels are fictional. There is no real university data and no deployment.

Verification for this phase was done on **Linux** (Ubuntu, Python 3.12.3, Node.js v22.23.4, npm 10.9.9). The commands below are the macOS Apple Silicon startup path. They were not run on a Mac.

## Repository structure

```text
frontend/     Vite + React + TypeScript, Tailwind CSS, shadcn/ui
backend/      FastAPI, Pydantic, SQLAlchemy 2.x, SQLite
docs/         Technical decisions
.github/      Optional CI (tests and frontend build only; no deploy)
README.md     This file
HANDOFF.md    Progress, evidence, and acceptance status
```

## Prerequisites (macOS, Apple Silicon)

1. Install [Homebrew](https://brew.sh).
2. Install Python 3.12 and Node.js 22 (npm 10 comes with Node 22):

```bash
brew install python@3.12 node@22
```

3. Homebrew keeps these keg-only. For the current shell:

```bash
export PATH="/opt/homebrew/opt/python@3.12/bin:/opt/homebrew/opt/node@22/bin:$PATH"
python3 --version   # Python 3.12.x
node --version      # v22.x
npm --version       # 10.x
```

SQLite is included with CPython. No database server is required.

## Start the backend

From the repository root, in terminal 1:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- Health: http://127.0.0.1:8000/api/health
- Interactive API docs: http://127.0.0.1:8000/docs

Startup creates `backend/data/auk_student_life.db` (gitignored). To initialize that file without leaving the server running:

```bash
python -m app.init_db
```

Optional overrides are listed in `backend/.env.example`. Copy it to `backend/.env` only if you need to change them. Do not put secrets in either file.

## Start the frontend

Leave the backend running. In terminal 2, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

- App: http://127.0.0.1:5173

The dev server proxies `/api` to `http://127.0.0.1:8000`. The shell calls `GET /api/health` and shows Loading, Connected, or Unreachable, including the database status from the JSON body.

`frontend/.env.example` documents `VITE_API_BASE_URL` (leave empty to use the proxy) and `DEV_PROXY_TARGET`.

## Tests and production build

Backend, with the virtualenv activated:

```bash
cd backend
source .venv/bin/activate
pytest
```

Frontend:

```bash
cd frontend
npm run lint
npm run build
```

`npm run build` runs `tsc -b` and `vite build`. Lint uses oxlint. Backend tests use pytest and HTTPX against a temporary SQLite file.

## Configuration

| Variable | Where | Default |
| --- | --- | --- |
| `DATABASE_URL` | backend | SQLite file `backend/data/auk_student_life.db` |
| `APP_NAME`, `APP_VERSION` | backend | Foundation app name and `0.1.0` |
| `CORS_ORIGINS` | backend | `http://localhost:5173`, `http://127.0.0.1:5173` |
| `VITE_API_BASE_URL` | frontend | Empty; browser calls same-origin `/api` |
| `DEV_PROXY_TARGET` | frontend dev server | `http://127.0.0.1:8000` |

## Scope

Phase A stops at the shell, health endpoint, and SQLite initialization. See `docs/DECISIONS.md` and `HANDOFF.md`.
