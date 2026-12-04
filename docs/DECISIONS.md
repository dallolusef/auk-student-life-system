# Technical decisions (Milestone 0)

Phase A decisions follow. Later phases are at the end of this file. Where they differ, Phase D1A is the current API behavior and Phase D1B is the current frontend behavior.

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

Ownership and assignment columns were not in Phase B3. That note expected a later tool such as Alembic, and `PRAGMA user_version` was still reset to 0. Phase C1 adds the columns with a small runner instead. See below.

## Phase C1 — assignment, note, status, and activity

### Why there is no Alembic

The change is two nullable columns, one new table, and a backfill on the existing SQLite file. A versioned runner in `backend/app/migrate.py` does that with the standard library and SQLAlchemy, which are already dependencies. Alembic would add a package and a revision directory for a single step. It was not added.

`create_all` still creates a missing table. It does not alter `requests`. The runner checks `PRAGMA table_info` and runs `ALTER TABLE requests ADD COLUMN` only when `assigned_to` or `clarification_note` is absent. It creates `request_events` only when that table is absent, using the same SQLAlchemy table the model uses. It never drops or rebuilds `requests`.

`PRAGMA user_version` is the schema marker. Version 1 means this step has been applied. Phase B1 set the pragma to 0 on every `init_db()` call, so 0 means "not stamped", not "already current". The runner still inspects the columns. A file that already has them is not altered again. The reset to 0 has been removed. When the pragma is already 1 it is not written again.

The column adds, the table create, the backfill, and the pragma update share one transaction. `create_all` commits before that transaction. On an old file it may create `request_events` first. If the process stops before the column add, the next startup sees the missing columns and finishes. Startup writes a sibling copy, `<stem>.c1-premigration-<UTC timestamp>.db`, only when the file is still the pre-C1 shape, using SQLite's backup API. The original is not deleted. A fresh file and an already migrated file are not copied, so a second server start does not keep making copies.

`ALTER TABLE` can only append columns. A migrated file therefore lists `assigned_to` and `clarification_note` after `updated_at`. A database created fresh lists them in model order, before the timestamps. Names, declared types, and nullability match. Fresh databases get the allow-list and the 2000-character limit as named table `CHECK`s. A migrated database keeps its original named checks and gets the same rules as column `CHECK`s, because SQLite cannot add a table constraint later. Both reject an unknown assignee and a note longer than 2000 characters. Changing the demo names later needs a new schema version. The `CHECK` written by `ALTER TABLE` does not update itself.

### No-op rules

A PATCH that stores the value already on the row does not insert an event and does not change `updated_at`. That includes `assigned_to: null` when the request is already unassigned, the same status, and a note that is unchanged after trimming. Empty and whitespace-only notes are stored as null, so a blank note on a request that already has a null note is the same no-op.

Assigning a request that is unassigned and `New` saves the assignee and sets `In Progress` in that same transaction. It writes `assignment_changed` and then `status_changed`, both with one timestamp. Ordering is `created_at`, then `id`, so the assignment row comes first when the times match. Reassignment updates `assigned_to` only. It keeps the status and the note. Clearing the assignee keeps the status and writes an assignment event whose `new_value` is null. No status other than `New` is changed automatically, and `New` changes only in the unassigned-to-assigned case. There is no other transition matrix. `Resolved` does not require a note.

`POST /api/requests` still accepts only the six Phase B1 fields. `assigned_to`, `clarification_note`, and `status` are extra fields and are HTTP 422.

### Activity and the demo actor

`request_events` is append-only. The API has no update or delete route for it. `GET /api/requests/{id}/activity` returns `{"items", "total"}` for the whole history, oldest first. This phase does not page it.

Event types are `created`, `assignment_changed`, and `status_changed`. A `created` event stores `previous_value` null and `new_value` `"New"`. The backfill uses the request's `created_at`, actor `demo-system`, and `new_value` `"New"`, because the pre-C1 API could only insert that status. A request that already has a `created` event is skipped. A row inserted outside the API receives one on the next `init_db()`.

Note edits are not recorded. There is no note event type, so the activity payload cannot contain the clarification text. The note remains a column on the request, and create, list, and detail return it inside `RequestRead`. `q` does not search that column. Hiding it from students has to be a server rule once roles exist. The list screen's choice to hide contact and description is still not access control, and the note is now another field those responses include.

`actor` is the constant `demo-system` on every row, including the backfill. A `CHECK` allows only that value. It labels the demo process. It is not an authenticated identity, and it must not be treated as one when Entra ID is added.

### These routes are not protected

The PATCH routes and the activity route are demo-only. Nothing checks who the caller is. Staff-only access is not enforced. Before any deployment, Microsoft Entra ID sign-in and server-side role checks have to sit in front of assignment, the note, status changes, and activity. The browser cannot be the place that rule lives. The demo assignee strings must not be turned into a stand-in for those accounts.

## Phase C2 — request management screen

### Where the request lives after a save

The detail page keeps one `StoredRequest` in React state, filled by the first `GET /api/requests/{id}`. Assignment, status, and note saves replace that object with the PATCH body. They do not call `GET /api/requests/{id}` again. The header badge, the details list, and a select that the user has not changed all read that object. A select the user has changed, and has not saved, is left alone when a different save returns. The status select is the exception only when it still matches the status from before the assignment save: assigning an unassigned `New` request then shows `In Progress` in the status select as well as on the badges.

The note textarea is separate state. It is set from the loaded request, from a successful note save, and from a successful clear. An assignment or status response does not write it, even when that response includes `clarification_note`. A failed save does not write it either. The counter uses the raw textarea length. **Save note** is disabled above 2000 characters, and `updateNote` refuses to send a string that long. The value that is sent is trimmed, and a blank trimmed value is `null`, matching the API.

### What gets fetched again

Activity is its own request, `GET /api/requests/{id}/activity`. It loads when the record is shown, and once after each successful mutation. A failed mutation does not refresh it. The list is rendered in the order the API returns, which is oldest first. Descriptions are derived in the client from `event_type`, `previous_value`, and `new_value`: "Request created", "Assigned to Hessa", "Reassigned from Hessa to Nouriah", "Unassigned (was Fay)", and "Status changed from New to In Progress". Previous and new values are also shown as their own lines when they are non-null.

### How `demo-system` is shown

`actor` stays on the client type because the payload has it, and the runtime check requires a string. The screen never prints that string. When the value is `demo-system`, the row says "Recorded by demo system". Any other actor string is omitted. That line is a label for the demo process. It is not an employee name, and the assignee list is not a list of accounts.

### The note is not hidden

The textarea is the only place the screen shows `clarification_note`. Activity rows are not given the note, and the list page does not render it. That is a display choice. `RequestRead` still includes the note on create, list, and detail, and any caller who can reach the process can read and change it. The helper text on the field says it is intended for Student Life employees and that this demo does not control access. Do not describe that as a secure or staff-only note. Hiding it from students has to be a server rule once roles exist. The same limit applies to the list hiding contact and description.

Assignee names and statuses are the constants `REQUEST_ASSIGNEES` and `REQUEST_STATUSES` in `frontend/src/lib/requests.ts`. The Unassigned option is a select value that maps to `null` and is not sent as a name. No new npm package was added. The screen uses the select, textarea, card, and button components already in `frontend/src/components/ui`.

## Phase D1A — backend authentication and authorization

Phase D1A is server-side only. The Phase C2 frontend is unchanged and does not send a session, so its request calls are HTTP 401 until a later frontend phase. There is no Microsoft Entra ID or Graph client. There is no new dashboard, report, resolution workflow, or meeting workflow.

### Password hashing

`argon2-cffi` 25.1.0 is the hasher. passlib is not a dependency. `PasswordHasher()` is used with its defaults: argon2id, time cost 3, memory cost 65536 KiB, parallelism 4, hash length 32, salt length 16. `backend/requirements.txt` remains a full freeze, so the hasher's transitive packages are pinned too: `argon2-cffi-bindings` 26.2.0, `cffi` 2.1.1, and `pycparser` 3.12. Those three are not called directly.

An unknown username is verified against a dummy argon2 hash so the failure still does the slow check. An inactive account is verified against its real hash and then rejected. All three failures return the same HTTP 401 body, `{"detail":"Invalid username or password."}`. The timing is similar, not a fixed cycle count. Argon2 itself is not constant-time to the byte.

### Sessions

The cookie name is `auk_session`. The value is `secrets.token_urlsafe(32)`. The `sessions.token_hash` column stores only the SHA-256 hex digest. Logout and expiry checks compare that digest. The raw token is not in the JSON body and is not logged by this code.

`Secure` follows `AUK_COOKIE_SECURE`, default false, so local `http://127.0.0.1` works. It must be true when the API is served over HTTPS. `HttpOnly`, `SameSite=Lax`, and `Path=/` are always set. `Max-Age` is `AUK_SESSION_TTL_SECONDS`, default 28800 (8 hours). That is an absolute expiry stored in `expires_at`. `AUK_SESSION_IDLE_TIMEOUT_SECONDS` defaults to 0, which disables the idle check. A positive value rejects a session whose `last_seen_at` is older than that many seconds. Expired rows are deleted when a request presents them, and other expired rows are deleted in the same check. A revoked row is left in place so a second use is still a rejection rather than a missing row.

Login always inserts a new session. If the request already had a session cookie, that one session is revoked. Other sessions for the same account stay valid until they expire or that client logs out. A failed login does not revoke anything. A session whose account is inactive is revoked on the next request, so turning the account back on does not resume it. `last_seen_at` is updated only after a state-changing request passes the CSRF check, so a rejected mutation does not extend an idle window.

`GET /api/auth/me` has to return the CSRF token on a later call. A hash cannot be turned back into that token, so `sessions.csrf_token` stores the secret. The session bearer token remains hashed. The CSRF secret is useless without the cookie, and cross-origin script reads of `/api/auth/me` are blocked by the explicit CORS list plus `SameSite=Lax`. Comparison of the header uses `hmac.compare_digest`.

### CSRF and CORS

Login does not require `X-CSRF-Token`. `SameSite=Lax` keeps the cookie off cross-site POST, and a present `Origin` must be on the trusted list. A missing `Origin` is allowed so curl and same-site non-browser clients work. Logout, request creation, and the PATCH routes require the header. A missing, empty, oversized, or mismatched token is HTTP 403 `{"detail":"CSRF validation failed."}`. On those routes the Origin check runs before the cookie check, so a cross-site mutation with an untrusted `Origin` is HTTP 403 even when no session is present.

`AUK_CORS_ORIGINS` is the trusted list. When it is unset, `CORS_ORIGINS` is still read, which keeps an existing local `.env` working. The default is `http://localhost:5173` and `http://127.0.0.1:5173`. `allow_credentials` is true. `*` raises at startup. Methods are GET, POST, PUT, PATCH, DELETE, and OPTIONS. Headers are `Accept`, `Content-Type`, and `X-CSRF-Token`. The same list is the Origin allow-list.

`/docs`, `/redoc`, and `/openapi.json` stay public. They describe the API and do not read request rows. That is a limitation, not an account boundary.

### Roles and response schemas

| Role | Create | List and detail | Assignment | Status | Note | Activity |
| --- | --- | --- | --- | --- | --- | --- |
| staff | Unowned intake | All rows, including null owners | Yes | Yes | Read and edit | Full, including `actor_user_id` |
| student_employee | HTTP 403 | All rows | Yes | HTTP 403 | HTTP 403 | All event types, no note text, no `actor_user_id` |
| student | Owner is the session user | Own `owner_user_id` only | HTTP 403 | HTTP 403 | HTTP 403 | Own `created` and `status_changed` only, no actor fields |

`RequestReadStaff`, `RequestReadStudentEmployee`, and `RequestReadStudent` are separate models. The note is a field only on the staff model, so a student or student-employee response cannot contain it as null. The student model also omits `assigned_to`, `assignee_display_name`, and `owner_user_id`. Staff and student employees see `assignee_display_name` from the staff account whose `staff_label` matches `assigned_to`, or null when no account has that label.

Students asking for another student's request, or for a historical row, get HTTP 404 with `{"detail":"Request not found"}`. That is the same body as a missing id, so the id is not confirmed. Assignment, status, and note check the role before loading the row, so a student receives HTTP 403 for those actions whether or not the id exists.

List filters still go through `apply_request_filters`. A student passes `owner_user_id`. Staff and student employees pass none, which does not add an owner predicate. Null owners therefore stay visible to staff and student employees and invisible to students. `q`, `category`, `status`, `limit`, and `offset` are unchanged.

`RequestCreate` still uses `extra='forbid'`. `owner_user_id`, `actor`, and `actor_user_id` are not fields, so a client that sends them gets HTTP 422. The owner and the actor are taken from the session inside the handler.

Staff may create a row with `owner_user_id` null. That keeps the Phase B2 intake flow, where a staff member records a request before a student account owns it. A student employee may not create. This is a product choice for Yousef to confirm. The alternative, blocking staff creation, would remove the current intake path. The alternative of letting a student employee create would need a rule for who owns that row, which this phase does not have.

Student activity omits assignment events because those values are staff labels, and it omits actor identity. Student employees see assignment and status values, and they see `actor` so a `demo-system` row stays distinguishable from a username recorded later. They do not see `actor_user_id`. Note text is not an event value for any role.

### Staff labels

`requests.assigned_to` is unchanged. Existing values stay. The assignment body is still the label, not a user id. Each of the six labels can belong to one staff row through `users.staff_label`, which is unique and required for `role = 'staff'` and null for every other role. The API does not require a matching account before it stores a label. Historical rows and a database that has not been seeded can still be assigned. The display name is null until the account exists. The trade-off is that the label is not a foreign key: a later rename of a label would not cascade, and the link is informational. Dropping or renaming `assigned_to` would have rewritten history, so it was not done.

### Activity actors and the table rebuild

Version 1 had `CHECK (actor = 'demo-system')`. SQLite cannot drop that check with `ALTER TABLE`. Version 2 rebuilds `request_events` inside the migration transaction: copy the referenced tables into a separate metadata so the foreign keys render, create `request_events_v2` without indexes, copy every row with `actor_type = 'system'` and `actor_user_id` null, compare counts, run `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, drop the old table, rename, and recreate `ix_request_events_request_id` and `ix_request_events_actor_user_id`. A table that already has `actor_user_id` and `actor_type` is not rebuilt. A row whose actor is not `demo-system` aborts the rebuild. `ALTER TABLE ADD COLUMN` was not enough because of the old check.

New API events set `actor` to the username, `actor_type` to `user`, and `actor_user_id` to the session user. The username is a snapshot. The client cannot send it. Historical and backfill rows stay `demo-system` / `system` / null. The backfill still runs and still skips a request that already has a `created` event.

No `UPDATE` or `DELETE` trigger was added. The API has no update or delete route for events. A trigger would also reject the activity ordering test, which rewrites one fixture timestamp to prove the list is ordered by `created_at` rather than insert order. Append-only is therefore an API rule, not a SQLite trigger.

### Migration

`PRAGMA user_version` 2 is the D1A schema. The runner applies version 1 and then version 2 in the caller's transaction. A version that is already above 2 is left alone. The runner never writes a lower version. Fresh databases, pre-C1 files (version 0, chained through version 1), and version 1 files all end at version 2 when they start below it. Startup still copies a pre-C1 file to `*.c1-premigration-*.db` and, separately, copies a file that is not yet version 2 to `*.d1a-premigration-*.db`. A second startup does not write another copy. Neither copy deletes the original. `init_db` does not insert users.

`requests.owner_user_id` is a nullable foreign key added with `ALTER TABLE` on an existing file, so historical rows stay null. Ownership is never inferred from `student_name`, `student_id`, or `student_contact`.

### What this phase does not do

No login rate limit, no lockout, no password-reset flow, no account-management API, and no second factor. Session fixation protection is the rotation described above, not a revocation of every device. OpenAPI docs are unauthenticated. Demo passwords exist only when someone runs the seed command, and only for local development. Phase D1B teaches the frontend the cookie and the CSRF header. See below.

## Phase D1B — frontend session and role portals

### Where the session lives

`AuthProvider` is the only owner of the signed-in account. On load it calls `GET /api/auth/me`. Until that finishes, the tree is the checking screen, so a protected page cannot flash. A 401 from that first call means signed out. A network failure shows a retry screen. Login posts the username and the password as typed (the username is trimmed, the password is not) and does not send `X-CSRF-Token`. The response's `csrf_token` is copied into React state.

`bindApiSession` copies that token and the role into module memory so `apiFetch` can see them without a prop on every call. The copy happens during render, before a child effect can fire. Logout and a session-expired 401 clear both places. Nothing in this path calls `localStorage` or `sessionStorage`. The session cookie remains HttpOnly and is sent with `credentials: "include"`, which also covers a non-empty `VITE_API_BASE_URL`.

### HTTP 401

`apiFetch` calls the unauthorized handler only for an authenticated request whose session epoch still matches. Login, logout, health, and the initial `/me` call are anonymous, so a rejected password is not described as an expired session. The handler bumps the epoch, drops the account, and navigates to `/login` with **Your session has expired. Sign in again.** A return path is kept when it is an in-app path the role may open. A request that was already in flight under the old epoch does not clear the new session.

### Role-aware routing

The same pages serve every role. The shell builds the sidebar from the role: students see **My requests** and **Create Request**; student employees see **Requests** and not create or reports; staff see the full set, including the Reports placeholder. `/requests/new` allows staff and students. `/reports` allows staff. Anyone else sees **Not permitted** inside the shell. After login, the app returns to the path that sent the user to `/login` when `canAccessPath` allows it, and otherwise to `/`.

HTTP 403 from a list or a detail call uses the same not-permitted state. HTTP 404 stays **Request not found**. The client does not guess that a 404 means "someone else's request."

### Types

`RoleRequest` is a union of the three response models. `parseRoleRequest` and `parseActivityEvent` take the signed-in role, require that role's keys, and build a new object from those keys only. A student payload that includes `assigned_to`, or a student-employee payload that includes `clarification_note`, is rejected instead of stripped or filled with null. `parseAuthUser` includes `staff_label` only when the role is staff and the key is present. The screens branch on those type guards, so a student page cannot render an assignee control from a field the parser did not copy.

### Student identity (D1B correction)

A student must not type the person the request is about. `users.student_id` and `users.student_email` are nullable. Only `role = student` may store them, and both are set together or both stay null. Staff and student employees keep both null. Unique indexes allow many nulls. SQLite cannot add the role check without rebuilding `users`, so that rule is enforced in `apply_account_identity` on insert and update. Version 3 adds the columns and indexes and does not fill them. A pre-migration copy is `*.d1b-premigration-*.db` only when the file is not already version 3.

`POST /api/requests` for a student accepts `category`, `subject`, and `description`. `student_name`, `student_id`, and `student_contact` are extra fields and are HTTP 422, and no row is written. The stored name is `display_name`, the stored id is `student_id`, and the stored contact is the normalized `student_email`. `owner_user_id` is the session user. If either identity column is null, the response is HTTP 409 `Your account has no registered student identity. Contact Student Life.` Staff creation is still the six-field unowned intake. Login and `GET /api/auth/me` include `student_id` and `student_email` for students, including null when they are unset, and omit both keys for every other role.

The demo seed sets Layla to `DEMO-2026-001` / `layla.demo@example.com` and Omar to `DEMO-2026-002` / `omar.demo@example.com`. Running it again fills those values on existing demo students and does not change a password hash unless `--reset-passwords` is passed. A uniqueness clash stops the command and does not overwrite the other account. Historical request rows, including one created under the old form with another name, are not rewritten.

## Phase D1C.1 — backend follow-ups

### Stored status and the Kuwait calendar

`follow_ups.status` is `Pending`, `Completed`, or `Cancelled`. Overdue is not a stored value. Kuwait is `Asia/Kuwait`, UTC+3, with no daylight-saving change, so the local date rolls at 21:00 UTC. A pending follow-up is overdue when its due date is before that calendar date. A pending follow-up due today is not overdue.

Upcoming is pending and due from today through seven days ahead, including today. Due today is therefore inside upcoming. Overdue, due today, and upcoming are each subsets of pending. Overdue does not overlap due today or upcoming. Completed and cancelled are counted on their own. The summary payload repeats that in `overlaps` so a client does not add the subsets to pending.

The queue is sorted by due date, then id, soonest first. `status=Pending` is the stored status and includes overdue and due-today rows. The computed filters are `overdue`, `due_today`, and `upcoming`.

### Who can be assigned

The assignee must be an active `staff` or `student_employee` account at the moment of create or reassign. A student, a missing id, and an inactive account are HTTP 422, and the row is not written. Leaving the assignee unchanged does not re-check that rule, so a person who is later deactivated can remain on an existing row until someone reassigns it. The database does not join `users.is_active` into a CHECK. A trigger would have been a second copy of the role rule and would have blocked fixture updates the way an append-only trigger would. The completion CHECK does require that a completed row has a note, a time, and a completing account, and that pending and cancelled rows have none of those.

### Permissions

Staff see and change every follow-up. Student employees see only rows assigned to their own account, including on the request list, the queue, and the summary. They may complete their own pending rows. They may not create, edit, reassign, or cancel. Students have no operational follow-up route, so those calls are HTTP 403 even when the id does not exist. A student employee who asks for a follow-up assigned to someone else gets HTTP 404 with the same body as a missing id. An employee who can see a row but cannot edit or cancel it gets HTTP 403.

Follow-up changes do not update the parent request's status or `updated_at`.

### Terminal transitions

Complete and cancel are conditional updates: `UPDATE follow_ups SET ... WHERE id = ? AND status = 'Pending'`. A student employee's complete also requires `assigned_user_id` to still be that account, in the same statement, so a reassignment that commits first cannot be completed by the previous assignee. If `rowcount` is not 1, the handler rolls back, re-reads, and returns HTTP 404 when the row is no longer visible to that employee or HTTP 409 when it is visible but no longer pending. The activity insert is in that same transaction, so the losing call does not keep an event. A no-op edit compares the stored fields first and writes nothing when they already match. Completed and cancelled rows are not moved back to pending. Role checks and, where the caller may not see the row, the 404 happen before the body is validated, so a student with a broken payload still receives HTTP 403.

### Activity

The event types are `followup_created`, `followup_edited`, `followup_completed`, and `followup_cancelled`. `request_events.followup_id` is set on those rows and left null on request events. Created, completed, and cancelled events store the status in `new_value`. An edit stores the sorted names of the fields that changed (`assigned_user_id`, `description`, `due_date`), not the description text and not the new assignee id. The value column is 64 characters, and putting both an id and a description in it would either overflow or copy the description. The follow-up row itself holds the current assignee, description, and note.

Staff see every follow-up event. Student employees see a follow-up event only when that follow-up is currently assigned to them, including events from before the assignment. Students see none. `followup_id` is left out of the JSON when it is null, so request events keep the keys they had before this phase. D1C.1 did not modify `frontend/`. Phase D1C.2 accepts these four event names for staff and student employees, rejects them for students, and renders `Follow-up #N` plus created, edited, completed, or cancelled. The edit event name is `followup_edited`. The history line does not include `previous_value` or `new_value` for these events, so a field name is not shown as follow-up text.

### Migration

`SCHEMA_VERSION` is 4. `_V3_VERSION` stays 3 so the version-3 backup and the identity-column step do not follow the latest constant. The runner still chains 0 → 1 → 2 → 3 → 4 and refuses to write a lower `user_version`.

SQLite cannot widen the event-type CHECK with `ALTER TABLE`. Version 4 rebuilds `request_events` inside the migration transaction when `followup_id` is missing or the check does not list `followup_created`: create `request_events_v4` from the model without indexes, copy every row, compare ids, timestamps, actors, values, and any existing `followup_id`, run `PRAGMA integrity_check` and `PRAGMA foreign_key_check`, drop, rename, and recreate the indexes including `ix_request_events_followup_id`. Historical rows that had no follow-up id keep null. Rows that already had one keep it. A table that already has the column and the new check is not rebuilt. A version-1 table is still rebuilt first for the actor columns; that rebuild now uses the version-4 model, so the follow-up step then sees the column and skips.

sqlite3's legacy transaction mode does not open a transaction for DDL. The runner issues `BEGIN` before the first schema statement so the copy, drop, and rename commit or roll back together. A failure restores `request_events` and leaves `user_version` unchanged. `PRAGMA foreign_keys` stays the connect-time setting and is not toggled inside the transaction.

Startup copies a file that is not yet version 4 to `*.d1c-premigration-*.db` before `create_all`. A fresh file and a file that is already version 4 are not copied. A second startup does not write another copy. The original is not deleted. The migration does not insert follow-ups and does not rewrite requests, users, or sessions.

## Phase D1C.2 — follow-ups on the request page

The detail page mounts the follow-up section only when the signed-in role is staff or student employee. A student route does not render it and does not call `/api/requests/{id}/follow-ups`, `/api/follow-ups`, or `/api/follow-ups/assignees`. Student employees call the request follow-up list and complete. They do not call the assignee directory and they do not receive create, edit, reassign, or cancel controls. Staff call the list, the directory, and the pending mutations. The API remains the authority: the page hides controls the role must not use, and a forbidden response is still shown as an error rather than retried.

Due dates stay strings. Display splits `YYYY-MM-DD` into day, month, and year. It does not construct a local `Date` from that string, so a date does not shift across the Kuwait midnight. Overdue and due today come from `is_overdue` and `is_due_today`. The client does not decide those from the clock.

A mutation uses the same `apiFetch` session and CSRF path as request management. The in-flight guard is a ref set before the await, and the button is disabled from that render. HTTP 401 still expires the session. HTTP 409, and HTTP 404 from a mutation, reload the follow-up list and bump activity history. They do not resubmit. Create, edit, and completion text stay in component state until the call succeeds, so a 422 or a network error does not clear the draft and does not replace an unsaved request-management note. Success increments `activityVersion` only. It does not call `GET /api/requests/{id}` again, so the parent status and the management drafts stay as they were.
