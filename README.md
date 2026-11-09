# AUK Student Life Request & Follow-Up System

University demo prototype (target April 2027) for recording unresolved student inquiries, assigning responsibility, tracking progress and follow-ups, and supporting management reporting.

**Milestone 0.** Phase A is the local React shell, `GET /api/health`, and SQLite initialization. Phase B1 adds the `requests` table and the request API on that same SQLite file. Phase B2 adds the Create Request page. Phase B3 adds the request list, search, filters, and a read-only request page. The app does not assign requests, record follow-ups, change status after creation, or authenticate. All labels and sample records are fictional. There is no real university data and no deployment.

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

Startup creates `backend/data/auk_student_life.db` (gitignored) and any tables registered on the SQLAlchemy `Base`, including `requests`. To initialize that file without leaving the server running:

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

## Create a request

Open http://127.0.0.1:5173/requests/new, or choose **Create Request** in the sidebar.

Enter fictional student information and request details, then choose **Submit request**. Every field is required. Spaces alone are rejected. Student ID is text, so leading zeros stay. On success the page shows the new request ID and status **New**, and it keeps what you typed until you choose **Create another request**. A failed submit, including a server validation error or a network error, also keeps what you typed.

The browser posts only these six fields to `POST /api/requests`: `student_name`, `student_id`, `student_contact`, `category`, `subject`, and `description`.

## Browse requests

Open http://127.0.0.1:5173/requests, or choose **Requests** in the sidebar. The list is newest first. Each row shows the request ID, subject, student name, category, status, and created date. Contact and description stay on the request page. That is a display choice, not a permission check: the API still returns the full record.

Search matches subject, student name, or student ID. Category and status narrow the same page. **Previous** and **Next** move through pages of 20. The line under the list reads `Showing X–Y of Z`. At a narrow width the rows become cards. Choose a row to open `/requests/<id>`. **Back to requests** returns to the list, including the search you had open when you came from that list.

The list keeps its choices in the query string:

| Param | Meaning |
| --- | --- |
| `q` | Search text. Spaces at the ends are ignored. More than 200 characters is ignored by the page. |
| `category` | One of the six category labels. An unknown value is ignored. |
| `status` | `New`, `Pending`, `In Progress`, `Awaiting Student Response`, or `Resolved`. An unknown value is ignored. |
| `page` | Page number, starting at 1. A missing, zero, or non-numeric page is page 1. |

Example: http://127.0.0.1:5173/requests?q=000123&category=Clubs%20%26%20Organizations&status=New&page=1

Refresh keeps those filters. The browser back and forward buttons move between them. A search string can show up in dev-server logs, so keep using fictional values.

`/requests/abc` and any other non-numeric id show **Request not found** without calling the API. A numeric id that is not in the database shows the same message from HTTP 404.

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
npm test
npm run lint
npm run build
```

`npm test` runs Vitest and React Testing Library against mocked API responses. `npm run build` runs `tsc -b` and `vite build`. Lint uses oxlint. Backend tests use pytest and HTTPX against a temporary SQLite file.

## Request API (Phase B1)

The process listens on `http://127.0.0.1:8000`. There is no authentication. Sample records must be fictional. Interactive docs are at `http://127.0.0.1:8000/docs`.

`POST /api/requests` creates one request and returns HTTP 201 with the stored JSON object. `status` is always `"New"`. The server sets `id`, `created_at`, and `updated_at`. Clients must not send those fields, or `status`. Any extra field is HTTP 422.

`GET /api/requests` returns one page, newest first (`created_at` descending, then `id` descending):

```json
{"items": [], "total": 0, "limit": 20, "offset": 0}
```

`total` is the number of rows that match the filters, ignoring `limit` and `offset`. With no filters it is the size of the whole collection. `limit` defaults to 20, and must be from 1 through 100. `offset` defaults to 0 and must be 0 or greater. Values outside those bounds, including non-integers, are HTTP 422. An `offset` past the last matching row is HTTP 200 with `"items": []` and the filtered `total`.

Optional list filters, combined with AND:

| Param | Rule |
| --- | --- |
| `q` | Trimmed. Empty after trimming is ignored. Longer than 200 characters is HTTP 422. Case-insensitive partial match on `subject`, `student_name`, or `student_id`. `%`, `_`, and `\` are literal characters, not wildcards. |
| `category` | An approved category label, or HTTP 422. |
| `status` | An approved status, or HTTP 422. |

`GET /api/requests?q=000123` matches a stored `student_id` of `00012345`. The response items are still full request objects.

`GET /api/requests/{request_id}` returns that request, or HTTP 404 with `{"detail":"Request not found"}`.

Surrounding whitespace is removed from every text field before the value is checked. Empty and whitespace-only values are HTTP 422. `student_id` is a JSON string so leading zeros are stored. A JSON number is HTTP 422. `category` must be exactly one of:

- `Clubs & Organizations`
- `Student Employment`
- `Allowances & Payments`
- `Student Activities & Events`
- `General Student Life Inquiries`
- `Other Requests`

`status` is one of `New`, `Pending`, `In Progress`, `Awaiting Student Response`, or `Resolved`. Phase B1 only writes `New`. There is no update or transition endpoint.

Maximum lengths, after trimming:

| Field | Maximum characters |
| --- | --- |
| `student_name` | 200 |
| `student_id` | 32 |
| `student_contact` | 254 |
| `subject` | 200 |
| `description` | 4000 |

`student_contact` is free text (an email address, a phone number, or a similar contact string). It is not parsed as an email address. Timestamps are UTC and are serialized with a `Z` suffix.

This is the HTTP 201 body from a fictional create on the Linux verification run:

```json
{
  "id": 1,
  "student_name": "Fictional Student",
  "student_id": "00012345",
  "student_contact": "fictional.student@example.test",
  "category": "General Student Life Inquiries",
  "subject": "Question about a campus club fair",
  "description": "Fictional inquiry used to verify the local request API. No real student is involved.",
  "status": "New",
  "created_at": "2026-11-09T10:12:01.313455Z",
  "updated_at": "2026-11-09T10:12:01.313455Z"
}
```

## Configuration

| Variable | Where | Default |
| --- | --- | --- |
| `DATABASE_URL` | backend | SQLite file `backend/data/auk_student_life.db` |
| `APP_NAME`, `APP_VERSION` | backend | Foundation app name and `0.1.0` |
| `CORS_ORIGINS` | backend | `http://localhost:5173`, `http://127.0.0.1:5173` |
| `VITE_API_BASE_URL` | frontend | Empty; browser calls same-origin `/api` |
| `DEV_PROXY_TARGET` | frontend dev server | `http://127.0.0.1:8000` |

## Scope

Phase A is the shell, health endpoint, and SQLite initialization. Phase B1 is the request table and the three request endpoints above. Phase B2 is the Create Request page. Phase B3 is the request list, search, filters, and read-only detail page. Assignment, follow-ups, status changes, roles, and authentication are not in this phase. See `docs/DECISIONS.md` and `HANDOFF.md`.
