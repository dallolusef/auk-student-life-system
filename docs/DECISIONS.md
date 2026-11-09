# Technical decisions (Milestone 0)

Phase A decisions follow. Phase B1, the `requests` table and API, is at the end of this file. Where they differ, Phase B1 is the current behavior.

## Stack

The approved stack is used as-is. Versions below are the ones installed and verified on Linux on 9 November 2026. Frontend ranges live in `frontend/package.json`; the lockfile pins the tree. Backend pins are the full `pip freeze` in `backend/requirements.txt`.

| Piece | Choice |
| --- | --- |
| UI | React 19.3.1, TypeScript 7.0.2, Vite 8.3.6 |
| Styling | Tailwind CSS 4.3.5 via `@tailwindcss/vite` (no `tailwind.config.js`) |
| Components | shadcn/ui 4.23.0, preset `nova`, style `base-nova`, Base UI 1.9.0 (not Radix) |
| Icons | lucide-react 1.70.0 |
| Routing | react-router-dom 7.18.5, client-side only |
| Lint | oxlint 1.92.0 (the Vite React-TS template's linter) |
| API | FastAPI 0.162.2, Pydantic 2.14.3, Uvicorn 0.54.0 |
| Database | SQLAlchemy 2.1.8, SQLite through the Python standard library |
| Tests | pytest 9.2.0, HTTPX 0.28.1 |
| Runtime used here | Python 3.12.3, Node.js 22.23.4, npm 10.9.9 |

shadcn's current Vite default is Base UI plus the nova preset. Components are source files under `frontend/src/components/ui/`, not a published component package. TypeScript 7 removed `baseUrl`, so the `@/` alias is only `paths` in `tsconfig.json` and `tsconfig.app.json`, mirrored in `vite.config.ts`.

## Dev proxy

The browser calls same-origin `/api/health`. The Vite dev server proxies `/api` to `DEV_PROXY_TARGET` (`http://127.0.0.1:8000` by default). That keeps the demo on one origin during development.

`VITE_API_BASE_URL` is optional. When it is empty, requests stay relative and use the proxy. Set it only to call the API origin directly. FastAPI still allows the local Vite origins through CORS for that case.

## Database initialization

- One SQLAlchemy `DeclarativeBase`. Phase A mapped no tables. Phase B1 maps `requests` on that same base; `init_db()` still creates it with `create_all`.
- `DATABASE_URL` defaults to `backend/data/auk_student_life.db`. Relative SQLite paths are resolved from `backend/`, not the shell's current directory.
- `init_db()` creates the parent directory, opens the engine, runs `Base.metadata.create_all`, and sets `PRAGMA user_version = 0`. With no mapped tables, that write is what stores a real SQLite header. A zero-byte file would otherwise still count as an empty database.
- The FastAPI lifespan calls `init_db()` on startup. `python -m app.init_db` does the same thing without serving HTTP.
- `GET /api/health` runs `SELECT 1` and returns `database.status` of `ok` or `error`. The HTTP status stays 200 so the shell can show Connected together with the database status. `status` is `degraded` when the database check fails.
- A session dependency, `get_db`, yields a session and closes it. Phase B1 request routes use it. The health route does not.
- Tests set `DATABASE_URL` to a temporary file and reset the global engine after each test.

## What was deferred

- Inquiry, assignment, follow-up, and report models and screens
- Roles and authentication (no production auth in this phase)
- Playwright end-to-end tests (approved for later, not scaffolded)
- Deployment, MongoDB, Vercel, and any other hosted service
- Real student or university records, secrets, and credentials

GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests and the frontend lint and build on Ubuntu. It does not deploy and does not use secrets.

## Phase B1 — request storage and API

### What was added

- `StudentRequest` in `backend/app/models.py`, table name `requests`.
- `POST /api/requests`, `GET /api/requests`, and `GET /api/requests/{request_id}` in `backend/app/requests.py`.
- Pydantic create, read, and list models in `backend/app/schemas.py`.
- No new database engine, no second SQLite file, and no migration tool. `init_db()` imports the model and calls `Base.metadata.create_all`. That adds a missing `requests` table and does not drop tables or rows. `PRAGMA user_version` stays 0, which is the Phase A write. It is not a schema version. A later migration cannot treat `user_version` as authoritative while `init_db()` keeps setting it to 0.

### Columns

| Column | Storage | Rule |
| --- | --- | --- |
| `id` | integer primary key | Database-generated. Clients cannot send it. |
| `student_name` | string, required | Trimmed. 1–200 characters. |
| `student_id` | string, required | Trimmed. 1–32 characters. Stored as text so leading zeros remain. JSON numbers are rejected. |
| `student_contact` | string, required | Trimmed. 1–254 characters. Free text, not an email parser. |
| `category` | string, required | One of the six approved labels, matched exactly after trimming. |
| `subject` | string, required | Trimmed. 1–200 characters. |
| `description` | string, required | Trimmed. 1–4000 characters. Internal whitespace is kept. |
| `status` | string, required | `New`, `Pending`, `In Progress`, `Awaiting Student Response`, or `Resolved`. The API only writes `New`. |
| `created_at`, `updated_at` | UTC datetime | Set together on insert. Clients cannot send them. |

SQLite `VARCHAR(n)` does not enforce the maximum lengths. The API does, through Pydantic. The database does enforce the category set, the status set, and non-empty text with `CHECK` constraints.

Approved categories:

- `Clubs & Organizations`
- `Student Employment`
- `Allowances & Payments`
- `Student Activities & Events`
- `General Student Life Inquiries`
- `Other Requests`

### API rules

- Create uses `extra='forbid'`. `id`, `status`, `created_at`, `updated_at`, and any other unknown field are HTTP 422, including a client sending `"status": "New"`.
- Missing required fields, unknown categories, and empty or whitespace-only strings are HTTP 422.
- The list envelope is `items`, `total`, `limit`, and `offset`. `total` ignores the page window. Sort is `created_at DESC, id DESC`. `limit` defaults to 20 and must be 1–100. `offset` defaults to 0 and must be ≥ 0. Out-of-range values are HTTP 422. An offset past the end is HTTP 200 with an empty `items` array.
- A missing id is HTTP 404 with `{"detail":"Request not found"}`.
- There is no update route and no status transition.

### Timestamps

SQLite's datetime type drops timezone information. `UtcDateTime` converts values to UTC before writing them and attaches UTC when reading them back. JSON uses a `Z` suffix, the same form as `GET /api/health`. The `sqlite3` CLI shows the UTC clock time without a suffix. On insert, one `before_insert` stamp is copied to both columns so they match.

### Other adjustments required by this phase

- Phase A tests asserted that `init_db()` created no tables (`test_init_db_creates_sqlite_file_without_tables` and `test_init_db_is_idempotent`). That contradicted adding `requests` through the same `create_all` path. Those two assertions now expect the `requests` table. The first test was renamed to `test_init_db_creates_sqlite_file_and_requests_table`. The health tests and the other database tests are unchanged. `test_init_db_keeps_existing_request_rows` checks that a second `init_db()` does not delete a fictional row.
- CORS `allow_methods` was `GET, OPTIONS`. `POST` was added so a browser on the Vite origin can call `POST /api/requests`. The Phase A check that `GET /api/health` echoes `http://127.0.0.1:5173` still passes.
- `backend/app/main.py` annotated a local variable with `Literal` without importing it. Function-body annotations are not evaluated on this Python 3.12, so the health route already ran. The import was added while that file was edited for the router. Health JSON is unchanged.

### Still deferred

- Changing status after insert, assignment, follow-ups, and reports
- The Requests screen (frontend files were not modified)
- Roles and authentication
- Playwright, deployment, and any hosted database
