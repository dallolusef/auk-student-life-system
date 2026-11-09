# Handoff — Milestone 0

Phase B1 is the latest backend slice. Phase A evidence is kept below as the record of that phase. Verification for both phases was done on **Linux**, not macOS.

## Phase B1 — request database and API

Date: 9 November 2026. Branch: `feature/m0-phase-b1-request-api`, created from `8fe9ee01c2a27fadd4d4ae6d45500c8493819cf6` (`origin/main`, merge of PR #1). Verification environment: **Linux** 6.12.113+ x86_64, Python 3.12.3. Not run on macOS.

Phase B1 stores fictional student requests in the existing SQLite file and exposes create, list, and fetch. It does not change status, assign work, record follow-ups, or modify `frontend/`.

### What is done

- `requests` table via the existing `Base` and `init_db()` / `create_all` path. `PRAGMA user_version` stays 0. A second init does not delete rows.
- `POST /api/requests` returns HTTP 201. Status defaults to `New`. Clients cannot send `id`, `status`, `created_at`, or `updated_at`.
- `GET /api/requests` returns `{items, total, limit, offset}`, newest first (`created_at` desc, `id` desc). `limit` default 20, maximum 100, minimum 1. `offset` minimum 0. Out-of-range values are HTTP 422.
- `GET /api/requests/{request_id}` returns the row, or HTTP 404.
- Text is trimmed. Empty and whitespace-only values, unknown categories, and non-string `student_id` values are HTTP 422. Leading zeros in `student_id` are kept.
- Documented maximum lengths: student name 200, student id 32, contact 254, subject 200, description 4000.
- Tests use pytest and HTTPX against a temporary SQLite file and fictional data. The dev database file `backend/data/auk_student_life.db` is gitignored and was not deleted.

### Verification evidence

Commands were run from this Linux machine. The pytest line was run from `backend/` with that directory's virtualenv.

`cd backend && .venv/bin/python -m pytest`

```text
...........................................                              [100%]
43 passed in 0.62s
```

`cd backend && .venv/bin/python -m pytest --collect-only -q`

```text
tests/test_db.py: 7
tests/test_health.py: 3
tests/test_requests.py: 33
```

Phase A had 9 tests (6 database, 3 health). Those health tests are unchanged. Two database tests had asserted that `init_db()` created no tables; they now expect `requests`, and the create-file test was renamed to `test_init_db_creates_sqlite_file_and_requests_table`. One new database test checks that `init_db()` keeps an existing fictional row. The 33 request tests cover create, default status, persistence through a new SQLAlchemy engine and session, get by id, 404, empty list, newest-first ordering with an id tie-break, pagination bounds, invalid category, missing fields, whitespace-only fields, unexpected fields (including client `id` and `status`), leading zeros, non-string `student_id`, and the documented max lengths.

There was no `backend/data/auk_student_life.db` before this run (only `data/.gitkeep`). It was not deleted. Uvicorn created it.

`cd backend && source .venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 8000`

```text
INFO:     Started server process [2798]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

`curl -si -X POST http://127.0.0.1:8000/api/requests -H 'Content-Type: application/json' -d '{"student_name":"Fictional Student","student_id":"00012345","student_contact":"fictional.student@example.test","category":"General Student Life Inquiries","subject":"Question about a campus club fair","description":"Fictional inquiry used to verify the local request API. No real student is involved."}'`

```text
HTTP/1.1 201 Created
date: Mon, 09 Nov 2026 10:12:00 GMT
server: uvicorn
content-length: 410
content-type: application/json
vary: Origin

{"id":1,"student_name":"Fictional Student","student_id":"00012345","student_contact":"fictional.student@example.test","category":"General Student Life Inquiries","subject":"Question about a campus club fair","description":"Fictional inquiry used to verify the local request API. No real student is involved.","status":"New","created_at":"2026-11-09T10:12:01.313455Z","updated_at":"2026-11-09T10:12:01.313455Z"}
```

`curl -si http://127.0.0.1:8000/api/requests/1`

```text
HTTP/1.1 200 OK
date: Mon, 09 Nov 2026 10:12:08 GMT
server: uvicorn
content-length: 410
content-type: application/json
vary: Origin

{"id":1,"student_name":"Fictional Student","student_id":"00012345","student_contact":"fictional.student@example.test","category":"General Student Life Inquiries","subject":"Question about a campus club fair","description":"Fictional inquiry used to verify the local request API. No real student is involved.","status":"New","created_at":"2026-11-09T10:12:01.313455Z","updated_at":"2026-11-09T10:12:01.313455Z"}
```

`curl -si http://127.0.0.1:8000/api/requests`

```text
HTTP/1.1 200 OK
date: Mon, 09 Nov 2026 10:12:08 GMT
server: uvicorn
content-length: 454
content-type: application/json
vary: Origin

{"items":[{"id":1,"student_name":"Fictional Student","student_id":"00012345","student_contact":"fictional.student@example.test","category":"General Student Life Inquiries","subject":"Question about a campus club fair","description":"Fictional inquiry used to verify the local request API. No real student is involved.","status":"New","created_at":"2026-11-09T10:12:01.313455Z","updated_at":"2026-11-09T10:12:01.313455Z"}],"total":1,"limit":20,"offset":0}
```

`curl -si http://127.0.0.1:8000/api/health`

```text
HTTP/1.1 200 OK
date: Mon, 09 Nov 2026 10:12:08 GMT
server: uvicorn
content-length: 192
content-type: application/json
vary: Origin

{"status":"ok","app_name":"AUK Student Life Request & Follow-Up System","version":"0.1.0","database":{"status":"ok","dialect":"sqlite","detail":null},"timestamp":"2026-11-09T10:12:08.438612Z"}
```

`sqlite3 -header -line data/auk_student_life.db "SELECT id, student_name, student_id, student_contact, category, subject, description, status, created_at, updated_at FROM requests;"`

```text
             id = 1
   student_name = Fictional Student
     student_id = 00012345
student_contact = fictional.student@example.test
       category = General Student Life Inquiries
        subject = Question about a campus club fair
    description = Fictional inquiry used to verify the local request API. No real student is involved.
         status = New
     created_at = 2026-11-09 10:12:01.313455
     updated_at = 2026-11-09 10:12:01.313455
```

`file data/auk_student_life.db` reported `SQLite 3.x database`. The file was 8192 bytes. `PRAGMA user_version` returned `0`. `student_id` in the file is the text `00012345`.

Uvicorn was then stopped (process 2798) and started again (process 2905) against the same file. `curl -si http://127.0.0.1:8000/api/requests/1` returned HTTP 200 and the same JSON body, including the original timestamps. `sqlite3 data/auk_student_life.db "SELECT id, student_id, status FROM requests;"` returned `1|00012345|New`.

`git diff --stat 8fe9ee0 -- frontend/` produced no output.

### Known limitations

- Verified on Linux only.
- No authentication. Any client that can reach the process can create and read requests.
- No status change, assignment, follow-up, or report endpoint. The approved status values are stored as a constraint and a response enum only.
- SQLite does not enforce the documented `VARCHAR` maximum lengths. Pydantic does. Category, status, and non-empty text are also `CHECK` constraints.
- The `sqlite3` CLI prints timestamps without a timezone suffix. The API attaches UTC and emits `Z`.
- `init_db()` sets `PRAGMA user_version = 0` on every call. That does not delete rows. It also means `user_version` is not a schema version.
- An offset past the end is an empty page (HTTP 200), not an error. Unknown list query parameters are ignored.
- The Requests screen is still the Phase A placeholder. `frontend/` was not changed.
- CORS now allows `POST` as well as `GET` and `OPTIONS`.

### Next steps (not started)

Wire the Requests screen to this API, still with fictional data. Status transitions, assignment, follow-ups, reports, and authentication are separate work and are not part of B1.

## Phase A (Foundation)

Date: 9 November 2026. Branch: `feature/m0-phase-a-foundation`. Verification environment: **Linux** (Ubuntu, kernel 6.12, Python 3.12.3, Node.js v22.23.4, npm 10.9.9). Not run on macOS.

Phase A is the application shell, `GET /api/health`, and SQLite initialization. There is no ticketing workflow, no ticket table, no roles, and no authentication.

### What is done

- Monorepo layout: `frontend/`, `backend/`, `docs/`, root `README.md`, this file, `.gitignore`, optional GitHub Actions CI.
- Frontend: Vite + React + TypeScript, Tailwind CSS v4, shadcn/ui (`components.json`, `@/` alias). Responsive shell with header, collapsible sidebar, and a sheet drawer below the `md` breakpoint. Placeholder pages: Dashboard, Requests, Reports, Settings.
- Health status calls `GET /api/health` (Vite dev proxy, overridable with `VITE_API_BASE_URL`) and renders Loading, Connected, or Unreachable, including `database.status` and dialect from the JSON.
- Backend: FastAPI + Pydantic response model, SQLAlchemy 2.x, SQLite at `backend/data/auk_student_life.db` (override with `DATABASE_URL`). `Base` has no mapped tables. `init_db()` runs on startup and via `python -m app.init_db`. Session dependency `get_db` is unused by routes.
- pytest + HTTPX tests for health, CORS for the Vite origin, degraded database status, and SQLite initialization on a temp file.
- No secrets, no `.env`, no real university data. `.env.example` files hold non-secret defaults only.

### Verification evidence

Commands were run from the repo on this Linux machine. Summaries below are the actual results.

#### Frontend install, lint, build

`cd frontend && npm ci && npm run lint && npm run build`

- `npm ci`: added 281 packages, audited 288, exit 0. Also reported 6 vulnerabilities (2 low, 4 moderate) in the shadcn CLI dependency tree. See limitations. Not force-fixed.
- `npm run lint` (oxlint): exit 0. Warnings only, in generated shadcn files (`button.tsx`, `badge.tsx`, `sidebar.tsx`, `use-mobile.ts`) and `health-context.tsx` (context exported next to the provider).
- `npm run build` (`tsc -b && vite build`): exit 0. Vite 8.3.6, 2329 modules, built in 407ms. Output included `dist/assets/index-Cr-Wf_It.js` (431.83 kB) and `dist/index.html`.

#### Backend install, database init, tests

`cd backend && python3 -m venv .venv && source .venv/bin/activate && python -m pip install --upgrade pip && pip install -r requirements.txt`

Install succeeded (FastAPI 0.162.2, Uvicorn 0.54.0, Pydantic 2.14.3, SQLAlchemy 2.1.8, HTTPX 0.28.1, pytest 9.2.0). This Linux image needed the `python3.12-venv` apt package before `venv` could be created. Homebrew Python on macOS includes venv; that apt step is not part of the macOS instructions.

`python -m pytest --override-ini='addopts=' -q`

```text
.........                                                                [100%]
9 passed in 0.21s
```

`rm -f data/auk_student_life.db` then `python -m app.init_db`:

```text
Database initialized: sqlite:////workspace/backend/data/auk_student_life.db
```

`file data/auk_student_life.db` reported `SQLite 3.x database`. `sqlite_master` listed no tables. `SELECT 1` returned `(1,)`.

#### API process

The dev database file was deleted, then Uvicorn was started:

`uvicorn app.main:app --host 127.0.0.1 --port 8000`

Log:

```text
INFO:     Started server process [4814]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

`curl -si http://127.0.0.1:8000/api/health`

```text
HTTP/1.1 200 OK
content-type: application/json
{"status":"ok","app_name":"AUK Student Life Request & Follow-Up System","version":"0.1.0","database":{"status":"ok","dialect":"sqlite","detail":null},"timestamp":"2026-11-09T08:56:39.244566Z"}
```

After that request the file `backend/data/auk_student_life.db` existed again (4096 bytes, `file` type SQLite 3.x). Startup had recreated it.

#### Frontend really calls the backend

`npm run dev` (Vite v8.3.6 ready at http://127.0.0.1:5173/).

`curl -si http://127.0.0.1:5173/api/health` returned HTTP 200, `server: uvicorn`, and the same health JSON (`timestamp` `2026-11-09T08:56:39.261142Z`).

Headless Chrome screenshots of http://127.0.0.1:5173/ show **Connected**, **Database ok**, and **sqlite** on desktop (1440×900) and on a 390×844 layout where the sidebar is replaced by the header toggle. A browser pass then opened Requests, Reports, and Settings (all placeholders) and opened the mobile navigation drawer. No Unreachable state.

### Acceptance criteria

| ID | Criterion | Result | Evidence |
| --- | --- | --- | --- |
| A1 | Monorepo structure | Pass | `frontend/`, `backend/`, `docs/`, `README.md`, `HANDOFF.md`, `.gitignore` |
| A2 | Frontend deps install | Pass | `npm ci` exit 0, 281 packages added |
| A3 | Frontend production build | Pass | `npm run build` exit 0 (`tsc -b` and Vite) |
| A4 | Backend deps install | Pass | venv + `pip install -r requirements.txt` exit 0 |
| A5 | FastAPI starts | Pass | Uvicorn log: Application startup complete on 127.0.0.1:8000 |
| A6 | `GET /api/health` 200 JSON | Pass | `curl -si` HTTP/1.1 200, content-type application/json, body above |
| A7 | SQLite initializes | Pass | File recreated on startup; `file` says SQLite 3.x; no application tables |
| A8 | Frontend real API request and display | Pass | Vite proxy `curl` returned backend JSON; UI showed Connected and Database ok |
| A9 | Backend tests pass | Pass | `9 passed in 0.21s` |
| A10 | README macOS commands | Pass | Homebrew, Python 3.12, Node 22, two-terminal start, tests, build. Linux noted as the verification OS |
| A11 | No real data or secrets | Pass | Fictional copy only. `.env.example` files have local defaults. No `.env`. Database path is gitignored |
| A12 | Pushed to the feature branch, not main | Pass once this commit is on the remote feature branch | Commit is only on `feature/m0-phase-a-foundation`. `main` is not modified. No pull request is opened |

### Known limitations

- Verified on Linux only. macOS commands in the README were not executed on a Mac.
- No inquiry records, assignment, follow-up, reports, roles, or authentication.
- `GET /api/health` stays HTTP 200 when the database check fails and sets `status` to `degraded`, so the UI can show the database field. Tests cover that case.
- oxlint exits 0 with warnings in upstream shadcn components.
- `npm audit` reports 6 issues (2 low, 4 moderate) under the `shadcn` CLI package (`deepmerge`, `minimatch` via `ts-morph`). `npm audit fix --force` would install `shadcn@1.0.0` and break this setup, so it was not applied. Those packages are the generator/CLI, not request-handling code.
- Playwright is not scaffolded.
- This Linux image required `python3.12-venv` from apt before `python3 -m venv` worked. That is an environment gap, not an application defect.
- Headless Chrome in this environment wrote screenshots and then did not exit until killed. The screenshots themselves were valid.

### Next steps (Phase A record)

At the end of Phase A, the next slice was the inquiry model and the Requests screen. Phase B1 added the table and the API only. The Requests screen is still a placeholder. Authentication was intentionally left unset.
