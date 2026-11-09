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
- The request list (Phase B1 did not modify frontend files)
- Roles and authentication
- Playwright as a project dependency, deployment, and any hosted database

## Phase B2 — create request page

### What was added

- `frontend/src/pages/create-request-page.tsx` at `/requests/new`.
- `frontend/src/lib/requests.ts` for the six-field payload, client validation, and `POST /api/requests`.
- shadcn source for `field`, `select`, `textarea`, and `label`. No new runtime npm package. The generated `field.tsx` referenced the `React` namespace without importing it. This project's `tsconfig.app.json` limits automatic types to `vite/client`, so those references were changed to a type import.
- A **Create Request** sidebar item. `/requests` remains the placeholder list. `isCurrent` treats `/requests` as an exact path so `/requests/new` does not highlight it.

### API payload

The page builds one object with exactly `student_name`, `student_id`, `student_contact`, `category`, `subject`, and `description`. It does not send `id`, `status`, `created_at`, or `updated_at`. Values are trimmed before they are sent, which matches `RequestCreate` (`str_strip_whitespace=True`). `student_id` stays a string. Category values are the six `RequestCategory` labels.

Client checks reject an empty string and a whitespace-only string, and they reject a trimmed value longer than the documented maximum. A FastAPI 422 `detail` list is mapped when `loc` contains one of those field names. Other 422 messages stay on the form-level alert. `fetch` failures do the same. Typed values stay until **Create another request** after a 201, or until the user edits them after an error.

### Color

Light-mode `--primary`, `--ring`, `--sidebar-primary`, and `--sidebar-ring` are burgundy (`oklch(0.37 0.13 18)` for the fill, `oklch(0.52 0.12 18)` for the ring). Cards, background, and muted surfaces stay neutral. Dark-mode primary is a lighter burgundy so the same tokens still have contrast. No university logo or external image was added.

### Frontend tests

Phase A and B1 had no frontend test runner. This phase adds devDependencies only:

| Package | Installed range |
| --- | --- |
| vitest | 5.1.0 |
| @testing-library/react | 16.3.3 |
| @testing-library/user-event | 14.6.8 |
| @testing-library/jest-dom | 7.0.1 |
| jsdom | 31.0.0 |

`npm test` is `vitest run`. jsdom does not provide `matchMedia`, which the existing sidebar hook calls, so the test setup supplies a stub. Tests mock `fetch`. GitHub Actions runs `npm test` between lint and build. Playwright is still not a project dependency. The browser check for this phase used the machine's Chrome directly.

## Phase B3 — request list, search, and read-only detail

### What was added

- `GET /api/requests` accepts optional `q`, `category`, and `status`. Filters combine with AND. `total` counts the filtered rows. `limit`, `offset`, newest-first ordering (`created_at` descending, then `id` descending), and the `{items, total, limit, offset}` envelope are unchanged.
- `q` is trimmed. Empty after trimming is no filter. Longer than 200 characters after trimming is HTTP 422. The match is a case-insensitive substring of `subject`, `student_name`, or `student_id`. `%`, `_`, and `\` are matched as literal characters through a bound `LIKE` pattern with an `ESCAPE` clause. The SQL is not built by string concatenation.
- `category` must be a `RequestCategory` value and `status` must be a `RequestStatus` value. Anything else is HTTP 422.
- `apply_request_filters` in `backend/app/requests.py` is the only place list filters are applied. A later access rule — a Student sees their own requests, a Student Employee or other staff member sees the requests they are permitted to see, and a Supervisor sees all — belongs in that function. This phase does not implement roles.
- `/requests` replaces the placeholder. It has search, category, status, and previous/next paging. `q`, `category`, `status`, and `page` live in the URL. Page size is 20. Changing a filter returns to page 1. Unknown category or status, a non-numeric or non-positive page, and a search longer than 200 characters are ignored instead of being sent to the API.
- `/requests/:id` is read-only. A non-numeric id is shown as not found and does not call the API. The back link keeps the list query string when the row was opened from the list.
- `frontend/src/components/ui/table.tsx` is the shadcn table source, added through the existing component style. No new runtime npm or Python package.

### List responses are not an access-control boundary

The list screen does not show `student_contact` or `description`. That is only a display choice. `GET /api/requests` and `GET /api/requests/{id}` still return the full `RequestRead` object, including contact and description, to any caller who can reach the process. That is acceptable only for this local fictional demo.

When Microsoft Entra ID sign-in is added — a future phase that needs AUK IT approval — the server must enforce who can see which rows inside `apply_request_filters`. The browser cannot be the place that rule lives. `student_id` on a request must not become the login identity. A person signs in as themselves; a request merely stores the fictional student identifier it is about.

The list payload can stay a full record until that sign-in work. After authentication exists, a summary list schema (without contact and description) is worth adding so a list response does not hand every caller the fields the screen hides.

Search text is stored in the page URL (`q`). Browsers, the dev server, and proxies can write that query string to logs. Do not type real student names or identifiers into it.

Ownership and assignment columns are not in this phase. Adding them later needs a non-destructive migration tool, such as Alembic. `init_db()` and `create_all` must not be used to drop or rewrite the existing `requests` table. `PRAGMA user_version` is still not a schema version.
