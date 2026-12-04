# AUK Student Life Request & Follow-Up System

University demo prototype (target April 2027) for recording unresolved student inquiries, assigning responsibility, tracking progress and follow-ups, and supporting management reporting.

**Milestone 0.** Phase A is the local React shell, `GET /api/health`, and SQLite initialization. Phase B1 adds the `requests` table and the request API on that same SQLite file. Phase B2 adds the Create Request page. Phase B3 adds the request list, search, filters, and a request page. Phase C1 adds assignment, one clarification note, status changes, and an activity history on the API. Phase C2 calls those routes from the request page and shows the assignee on the list. Phase D1A adds backend accounts, server-side sessions, and role checks. Phase D1B is the signed-in frontend: a login page, a session restored from `GET /api/auth/me`, and staff, student-employee, and student portals. Phase D1C.1 records follow-ups in the API. Phase D1C.2 shows them on the request page for staff and student employees. Students do not see them. Reports are not in this phase. All labels and sample records are fictional. There is no real university data and no deployment.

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

Startup creates `backend/data/auk_student_life.db` (gitignored) and any tables registered on the SQLAlchemy `Base`, including `requests`, `users`, and `sessions`. It migrates an older file and does not create accounts. To initialize that file without leaving the server running:

```bash
python -m app.init_db
```

Demo accounts are a separate local-development command. See [Authentication](#authentication-phase-d1a). Do not run that command against a production database.

Optional overrides are listed in `backend/.env.example`. Copy it to `backend/.env` only if you need to change them. Do not put secrets in either file.

## Start the frontend

Leave the backend running. In terminal 2, from the repository root:

```bash
cd frontend
npm ci
npm run dev
```

- App: http://127.0.0.1:5173

The dev server proxies `/api` to `http://127.0.0.1:8000`. The shell calls `GET /api/health` and shows Loading, Connected, or Unreachable, including the database status from the JSON body. Health stays public. Every other screen waits for `GET /api/auth/me`. The browser sends the session cookie with `credentials: "include"`. State-changing calls also send `X-CSRF-Token`. That token is kept in memory for the tab. It is not written to `localStorage` or `sessionStorage`.

`frontend/.env.example` documents `VITE_API_BASE_URL` (leave empty to use the proxy) and `DEV_PROXY_TARGET`.

## Sign in (Phase D1B)

Open http://127.0.0.1:5173/. The app shows **Checking your session**, then **Sign in** when no cookie is present. The form asks for a username and a password (`type="password"`). A wrong password, an unknown username, and an inactive account all show **Invalid username or password.** The page does not list demo usernames or passwords.

Create the local demo accounts only when you intend to sign in. From `backend/`, with the virtualenv activated, set `AUK_DEMO_PASSWORD` to a throwaway value so the command does not print a password:

```bash
export AUK_DEMO_PASSWORD='use-a-throwaway-local-value'
python -m app.seed_demo_accounts
```

If `AUK_DEMO_PASSWORD` is unset, the command prints one random password once and marks it `LOCAL-DEVELOPMENT-ONLY`. Do not commit that value. Running the command again does not change existing passwords. The command refuses to run when `AUK_ENV=production` or `AUK_PRODUCTION` is true. Account usernames are in [Authentication](#authentication-phase-d1a).

| Role | After sign-in | Can create | Queue | Assign | Status | Staff note |
| --- | --- | --- | --- | --- | --- | --- |
| Staff | Dashboard, Requests, Create Request, Reports | Unowned intake | All rows | Yes | Yes | Read and edit |
| Student employee | Dashboard and Requests | No | All rows, without the note | Yes | No | No |
| Student | Dashboard, My requests, Create Request | Owns the new row. Name, student ID, and email come from the account | Own rows only | No | No | No |

A page the role cannot open shows **Not permitted**. HTTP 403 from the API does the same. HTTP 404 shows **Request not found**, including when a student asks for a row they do not own. A later HTTP 401 clears the session and returns to **Sign in** with **Your session has expired. Sign in again.** **Log out** calls `POST /api/auth/logout` with the CSRF header, then returns to the login page. The shell shows the display name and the role. The sidebar badge reads **Phase D1B**.

### Manual check for the three roles

Use fictional request text only. Start the backend, seed the demo accounts, and start the frontend as above. Sign in once as a staff account, once as `samira.employee.demo`, and once as `layla.student.demo` or `omar.student.demo`. Use the password from the seed command. Do not put that password in a screenshot or a commit.

1. Staff: open **Requests**, create one fictional request, open it, assign **Hessa**, save a staff note, and change the status. Activity includes the actor line. **Follow-ups** sits under Request Management. Add a fictional follow-up, then **Log out**.
2. Student employee: the sidebar has no **Create Request** and no **Reports**. Open a request. Assignment is available. Status and the note are not on the page. Follow-ups show only rows assigned to that account, with **Complete follow-up** and no add, edit, or cancel control. **Log out**.
3. Student: the sidebar says **My requests**. **Create Request** shows the signed-in name, student ID, and email as read-only. Category, subject, and description are the only fields you type. The list does not show an assignee. The request page has status and activity, and it does not show an assignee, an actor, a note, **Request Management**, or **Follow-ups**. `/reports` shows **Not permitted**.

Demo students receive a fictional id and `example.com` email from the seed command: `layla.student.demo` is `DEMO-2026-001` / `layla.demo@example.com`, and `omar.student.demo` is `DEMO-2026-002` / `omar.demo@example.com`. A student account without those values cannot submit a request. Staff still type the student details for an unowned intake row. A student who sends a name, student id, or contact in the JSON is rejected and nothing is stored.

## Create a request

Sign in as staff or as a student. Open http://127.0.0.1:5173/requests/new, or choose **Create Request** in the sidebar. A student employee who opens that address sees **Not permitted**.

Enter fictional student information and request details, then choose **Submit request**. Every field is required. Spaces alone are rejected. Student ID is text, so leading zeros stay. On success the page shows the new request ID and status **New**, and it keeps what you typed until you choose **Create another request**. A failed submit, including a server validation error or a network error, also keeps what you typed.

The browser posts only these six fields to `POST /api/requests`: `student_name`, `student_id`, `student_contact`, `category`, `subject`, and `description`.

## Browse requests

Open http://127.0.0.1:5173/requests, or choose **Requests** in the sidebar. The list is newest first. Each row shows the request ID, subject, student name, category, status, assignee, and created date. An empty assignee is shown as **Unassigned**. Contact, description, and the clarification note stay off the list. That is a display choice, not a permission check: the API still returns the full record, including the note.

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

## Manage a request (Phase C2, limited by Phase D1B)

Open a row. What you can change depends on the signed-in role. Staff see **Request Management** with assignment, status, and the staff note. A student employee sees assignment only. A student does not see **Request Management**, the assignee, or the note. The note help text says students and student employees do not receive it. The server omits that field; the page does not invent it.

For a staff account, **Request Management** edits three things, each with its own **Save** button:

- **Assigned To** is Unassigned, or one of Hessa, Fay, Zainah Zakarneh, Anas, Mohammed, and Nouriah. Unassigned sends `null`. After a successful save, the page shows the request returned by `PATCH /api/requests/{id}/assignment`, including status. Assigning an unassigned **New** request therefore shows **In Progress** immediately. Reassigning leaves the status as the response reports it.
- **Request Status** is one of the five statuses. **Save status** calls `PATCH /api/requests/{id}/status` and shows the returned status.
- **Internal Clarification Note** is optional. The counter is `length / 2000`. A longer value cannot be saved. **Save note** trims the text and sends `null` when the remainder is blank. **Clear note** sends `null`. The help text says the note is intended for Student Life employees and is not access-controlled in this demo. The API does not check who the caller is.

The controls disable and show a pending label while a save is in flight. Success and error text is in an `aria-live` region. A 422 body is turned into a short message. A network failure or HTTP 404 is shown the same way. Typed note text stays in the field when a save fails. Saving assignment or status does not replace an unsaved note.

**Activity History** loads `GET /api/requests/{id}/activity` and lists it oldest first. Each row has a short description, the previous value when there is one, the new value when there is one, and the UTC timestamp used on the rest of the page. `demo-system` is labeled **Recorded by demo system**. The note text is not in this list. A successful save refreshes the activity list once. The request itself is taken from the PATCH response and is not fetched again.

The sidebar badge reads **Phase D1B**.

### Manual check

Use fictional values only. Start the backend and the frontend as above.

1. Create two requests from **Create Request**.
2. Open **Requests**. Confirm one column, or on a narrow window one card field, says **Assigned To** and both rows say **Unassigned**. Search, category, status, and previous/next still work.
3. Open the first request. In **Assigned To**, choose **Hessa** and **Save assignment**. The status badges and **Request Status** become **In Progress**. **Activity History** gains an assignment row and a status row. The actor line says **Recorded by demo system**.
4. Choose **Nouriah** and save again. The status stays **In Progress**. The new activity row reads **Reassigned from Hessa to Nouriah**.
5. Type an internal note and **Save note**. The counter moves. The note remains in the textarea. It does not appear in **Activity History**.
6. Change **Request Status** to **Resolved** and save. The badges update. The note text is still in the textarea.
7. **Clear note**. The textarea is empty and the stored note is null.
8. Stop the API and try to save. The error stays on the page and the textarea keeps what you typed. Start the API again before the next check.
9. Open `/requests/99999` and confirm **Request not found**.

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

The process listens on `http://127.0.0.1:8000`. Phase D1A requires a session for every `/api/requests` route, and Phase D1C.1 requires one for every `/api/follow-ups` route. Sample records must be fictional. Interactive docs are at `http://127.0.0.1:8000/docs` and are not behind a session.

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

`status` is one of `New`, `Pending`, `In Progress`, `Awaiting Student Response`, or `Resolved`. `POST /api/requests` still writes `New` only. Phase C1 can change it afterward. See below.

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

Phase C1 adds `assigned_to` and `clarification_note` to every request object. Both are `null` on create. A current create also includes those two keys.

## Request management API (Phase C1)

**These mutation routes are a local demo only.** There is no authentication. Staff-only access is not enforced. Any client that can reach the process can assign a request, change its status, read or edit the clarification note, and read the activity list. Do not deploy this API until sign-in (Microsoft Entra ID, when AUK IT approves it) and server-side role checks protect every one of these routes. The assignee names are temporary demo labels, not accounts.

`POST /api/requests` still accepts exactly the six Phase B1 fields. `assigned_to`, `clarification_note`, `status`, and any other extra field are HTTP 422.

Each PATCH body uses `extra='forbid'`. The required key must be present. A missing key or an unknown key is HTTP 422. An unknown request id is HTTP 404 with `{"detail":"Request not found"}`. One call commits in a single database transaction. Each PATCH returns the updated request.

Demo assignees, matched exactly:

- `Hessa`
- `Fay`
- `Zainah Zakarneh`
- `Anas`
- `Mohammed`
- `Nouriah`

Any other name, including a different case or surrounding spaces, is HTTP 422. `null` clears the assignee. Empty string does not.

Assigning a request that is unassigned and `New` also sets the status to `In Progress`, updates `updated_at`, and records an assignment event and a status event. Reassigning keeps the current status and the note. Clearing the assignee keeps the status. No other status is changed automatically. Sending the assignee that is already stored, including `null` when the request is already unassigned, does not write an event and does not change `updated_at`.

`clarification_note` is one optional internal staff note, at most 2000 characters after surrounding whitespace is removed. Empty and whitespace-only values are stored as `null`. A longer value is HTTP 422. The same stored text again does not change `updated_at`. Note edits are not written to the activity history, and the activity payload never contains the note text. The note is still part of the request object returned by create, list, and detail. That is acceptable only for this unauthenticated demo. `q` does not search the note.

`status` may be set to any of the five approved values. There is no further transition rule. A note is not required, including for `Resolved`. An unknown value is HTTP 422. Sending the current status does not write an event and does not change `updated_at`.

`GET /api/requests/{request_id}/activity` returns the full history, oldest first (`created_at`, then `id`):

```json
{"items": [], "total": 0}
```

There is no paging, and there is no update or delete route for events. `actor` is always `"demo-system"`. That string labels the demo process. It is not an authenticated user. A `created` event stores `previous_value` null and `new_value` `"New"`. Assignment events store the previous and new assignee, or null. Status events store the previous and new status.

CORS allows `PATCH` as well as `GET`, `POST`, and `OPTIONS`.

### Migration

Startup still calls `init_db()`. `create_all` adds a missing table and does not add columns to `requests`. A small runner then, inside one transaction:

- adds `assigned_to` and `clarification_note` only when `PRAGMA table_info` shows they are missing
- creates `request_events` when that table is missing
- inserts one `created` event for each request that does not already have one, using that request's `created_at`, actor `demo-system`, and `new_value` `"New"`
- sets `PRAGMA user_version` to `1` when it is not already `1`

It does not drop or rebuild `requests`. Running it again does not add columns, events, or another backup. Phase B1 used to set `user_version` back to `0` on every startup. That write is gone.

Before changing a file that still has the pre-C1 shape, startup writes a sibling copy named `<stem>.c1-premigration-<UTC timestamp>.db` using SQLite's backup API. The original is not deleted. A fresh database and a database that already has the C1 columns are not copied. The copy is gitignored with the other `*.db` files.

`ALTER TABLE` appends columns, so a migrated file lists the new columns after `updated_at`. A database created fresh lists them before the timestamps. The column names, declared types, and nullability match.

### curl examples

From a machine where the API is already running. Use fictional values only.

```bash
curl -s -X POST http://127.0.0.1:8000/api/requests \
  -H 'Content-Type: application/json' \
  -d '{"student_name":"Fictional Student Three","student_id":"00033333","student_contact":"third.student@example.test","category":"Student Activities & Events","subject":"Question about a fictional club fair","description":"Fictional inquiry used to exercise assignment, a staff note, and status. No real student is involved."}'

curl -s -X PATCH http://127.0.0.1:8000/api/requests/3/assignment \
  -H 'Content-Type: application/json' \
  -d '{"assigned_to":"Hessa"}'

curl -s -X PATCH http://127.0.0.1:8000/api/requests/3/note \
  -H 'Content-Type: application/json' \
  -d '{"clarification_note":"  Fictional staff note about the club fair.  "}'

curl -s -X PATCH http://127.0.0.1:8000/api/requests/3/status \
  -H 'Content-Type: application/json' \
  -d '{"status":"Awaiting Student Response"}'

curl -s http://127.0.0.1:8000/api/requests/3/activity
```

On the Linux check, assigning `Hessa` to a new unassigned request returned `"status":"In Progress"` and `"assigned_to":"Hessa"`. The note route stored the trimmed sentence. The activity list contained `created`, `assignment_changed`, and `status_changed`, with `"actor":"demo-system"`, and did not contain the note text. The captured responses are in `HANDOFF.md`.

### Manual check

1. Start the backend as above.
2. Create one fictional request with the POST example. Confirm `assigned_to` and `clarification_note` are null and `status` is `New`.
3. Assign `Hessa`. Confirm the status is `In Progress` and `updated_at` changed.
4. Assign `Fay`. Confirm the status did not change.
5. Save a note, then set the status to `Resolved`. Confirm the note is still present and a note is not required.
6. Open `/activity`. Confirm the note text is absent, `actor` is `demo-system`, and the rows are oldest first.
7. Repeat the same status. Confirm `updated_at` is unchanged.
8. To see the migration, point `DATABASE_URL` at a copy of a pre-C1 SQLite file and start the server once. The original rows remain, the new columns are null, each old row has one `created` event, `PRAGMA user_version` is `1`, and a `*.c1-premigration-*.db` file sits beside the database. Start the server again and confirm that file was not copied a second time.

## Authentication (Phase D1A)

Accounts have one of three roles: `staff`, `student_employee`, or `student`. The API checks the role on the server. `GET /api/health` and `POST /api/auth/login` are public. Everything under `/api/requests` and `/api/follow-ups`, plus logout and `/api/auth/me`, requires a session. A missing or rejected session is HTTP 401 with `{"detail":"Not authenticated."}`. A role that may not perform the action is HTTP 403 with `{"detail":"Forbidden."}`. A student who asks for another person's request, or for a historical row with no owner, gets HTTP 404 `{"detail":"Request not found"}`, the same body as a missing id.

| Role | Create | List and detail | Assign | Status | Note | Activity |
| --- | --- | --- | --- | --- | --- | --- |
| staff | Unowned intake (`owner_user_id` null) | All rows, including historical | Yes | Yes | Read and edit | Full, including `actor_user_id` |
| student_employee | No | All rows, without `clarification_note` | Yes | No | No | Request events, plus follow-up events only while that follow-up is assigned to them. No note text, no `actor_user_id` |
| student | Owns the new row | Own rows only | No | No | No | Own `created` and `status_changed` events. No follow-up events, no actor, and no assignee |

`POST /api/auth/login` accepts `{"username","password"}`. Unknown user, wrong password, and inactive account all return HTTP 401 `{"detail":"Invalid username or password."}`. The session token is only in the `auk_session` cookie: HttpOnly, `SameSite=Lax`, `Path=/`, `Max-Age` equal to the absolute lifetime. `Secure` is off unless `AUK_COOKIE_SECURE` is true. Set that to true before serving the API over HTTPS. The database stores the SHA-256 hex digest of the cookie value, not the value itself. Login and `GET /api/auth/me` return `id`, `username`, `display_name`, `role`, `csrf_token`, and `staff_label` when the role is staff. They do not return the session token, the password, or the password hash.

Logout and every other state-changing call must send that `csrf_token` in the `X-CSRF-Token` header. A missing or wrong token is HTTP 403. Login does not use that header. If the request includes an `Origin` header, it must be one of the trusted origins; a curl command that omits `Origin` is accepted. `POST /api/auth/logout` revokes the server session and clears the cookie.

Create a local demo set only when you intend to sign in. From `backend/`, with the virtualenv activated:

```bash
python -m app.seed_demo_accounts
```

That creates six staff accounts (`hessa.demo`, `fay.demo`, `zainah.zakarneh.demo`, `anas.demo`, `mohammed.demo`, `nouriah.demo`), one student employee (`samira.employee.demo`), and two students (`layla.student.demo`, `omar.student.demo`). Display names include the word Demo. Staff labels stay the six assignment labels. If `AUK_DEMO_PASSWORD` is set, that value is used and is not printed. Otherwise one random password is printed once and marked `LOCAL-DEVELOPMENT-ONLY`. Running the command again does not change existing passwords. It does fill the fictional student id and email on `layla.student.demo` and `omar.student.demo` when those values are missing. `--reset-passwords` replaces the password on those demo usernames only. The command refuses to run when `AUK_ENV=production` or `AUK_PRODUCTION` is true. It is not run on API startup.

Example, after seeding. Replace the password and the CSRF token. Do not commit either.

```bash
curl -sS -c /tmp/auk.cookies -H 'Content-Type: application/json' \
  -d '{"username":"hessa.demo","password":"<printed demo password>"}' \
  http://127.0.0.1:8000/api/auth/login

curl -sS -b /tmp/auk.cookies http://127.0.0.1:8000/api/auth/me

curl -sS -b /tmp/auk.cookies -H 'Content-Type: application/json' \
  -H 'X-CSRF-Token: <csrf_token from login or /me>' \
  -d '{"status":"Pending"}' \
  -X PATCH http://127.0.0.1:8000/api/requests/1/status

curl -sS -b /tmp/auk.cookies -H 'X-CSRF-Token: <csrf_token>' \
  -X POST http://127.0.0.1:8000/api/auth/logout
```

Trusted browser origins come from `AUK_CORS_ORIGINS` (or `CORS_ORIGINS` when the new name is unset). The default is `http://localhost:5173` and `http://127.0.0.1:5173`. Credentials are allowed. `*` is rejected. Allowed methods are GET, POST, PUT, PATCH, DELETE, and OPTIONS. Allowed headers are `Accept`, `Content-Type`, and `X-CSRF-Token`.

There is no login rate limit and no account lockout. There is no Microsoft sign-in. See `docs/DECISIONS.md`.

## Follow-ups (Phase D1C.1 and D1C.2)

The API stores follow-ups. On a request page, staff and student employees see a **Follow-ups** section between Request Management and Activity History. Students do not see that section, and the page does not call the follow-up routes for them. There is no dashboard counter and no separate follow-up queue screen. One follow-up belongs to one request and one assignee. The stored statuses are `Pending`, `Completed`, and `Cancelled`. Overdue is not stored. A row is overdue when it is pending and its due date is before today's calendar date in `Asia/Kuwait` (UTC+3, no daylight-saving change). A pending follow-up due today is not overdue. Upcoming means pending and due from today through seven days ahead, including today, so due today is also upcoming. Overdue, due today, and upcoming are subsets of pending. Overdue does not overlap due today or upcoming. Completed and cancelled are separate from pending.

Only an active `staff` or `student_employee` account can be assigned. Creating, editing, completing, or cancelling a follow-up does not change the parent request's status.

| Role | View | Create and edit | Complete | Cancel | Summary | Assignees |
| --- | --- | --- | --- | --- | --- | --- |
| staff | All | Yes. Edit is pending only | Pending only | Pending only | All counters | Active staff and student employees |
| student_employee | Assigned to that account | No | Own pending follow-ups | No | Own counters | No |
| student | No | No | No | No | No | No |

A missing session is HTTP 401. A role that cannot perform the action is HTTP 403. A student employee who opens a follow-up assigned to someone else gets HTTP 404 `{"detail":"Follow-up not found"}`, the same body as a missing id. Students receive HTTP 403 on these routes.

`POST /api/requests/{request_id}/follow-ups` accepts `assigned_user_id`, `description`, and `due_date` (`YYYY-MM-DD`). Status, the creator, completion fields, ids, and timestamps are extra fields and are HTTP 422. The new row is Pending.

`PATCH /api/follow-ups/{followup_id}` accepts any of those three fields. Sending the stored values again does not write an event and does not change `updated_at`. Only a pending row can be edited. `POST /api/follow-ups/{followup_id}/complete` requires a non-blank `completion_note`. The server records the signed-in account and the time. `POST /api/follow-ups/{followup_id}/cancel` accepts an empty JSON object. Completed and cancelled rows stay that way. A second complete or cancel, or any other terminal change that loses the race, is HTTP 409 `{"detail":"Follow-up is no longer pending."}` and does not write another event.

`GET /api/follow-ups` is the queue, soonest due date first. Query parameters are `limit` (default 20, maximum 100), `offset`, `status` (`Pending`, `Completed`, `Cancelled`, `overdue`, `due_today`, or `upcoming`), `assigned_user_id`, `request_id`, `due_from`, and `due_to`. `GET /api/requests/{request_id}/follow-ups` lists that request and is not paged. `GET /api/follow-ups/summary` returns `pending`, `overdue`, `due_today`, `upcoming`, `completed`, `cancelled`, and an `overlaps` string. `GET /api/follow-ups/assignees` is staff only.

Activity types are `followup_created`, `followup_edited`, `followup_completed`, and `followup_cancelled`. `followup_id` on the event points at that follow-up. `previous_value` and `new_value` are a status or the names of the fields an edit changed. They do not contain the description or the completion note. Staff see every follow-up event. Student employees see those events only for follow-ups currently assigned to them. Students see none. The history line reads `Follow-up #3 edited` (or created, completed, or cancelled) and does not print those values. The follow-up write and its event commit in the same transaction. Mutations use the session cookie and `X-CSRF-Token`.

On the request page, a description is required and at most 4000 characters, a due date is a `YYYY-MM-DD` value and may be in the past, and an assignee is required. Completing requires a note of at most 2000 characters. Pending rows can change. Completed and cancelled rows cannot. A failed save keeps what was typed. A conflict reloads the follow-ups and the activity list and does not send the change again. The parent request status is not updated by these actions.

Schema version is 4. Version 3 stays a separate constant. Startup adds `follow_ups` and rebuilds `request_events` when the event-type check or `followup_id` is missing, copying event ids, timestamps, actors, and values. Older rows keep a null `followup_id`. A database that is not yet version 4 is copied to `<stem>.d1c-premigration-<UTC timestamp>.db` before it is changed. A second startup does not write another copy. `PRAGMA user_version` is never lowered.

## Configuration

| Variable | Where | Default |
| --- | --- | --- |
| `DATABASE_URL` | backend | SQLite file `backend/data/auk_student_life.db` |
| `APP_NAME`, `APP_VERSION` | backend | Foundation app name and `0.1.0` |
| `AUK_CORS_ORIGINS` | backend | Unset. When unset, `CORS_ORIGINS` is used. |
| `CORS_ORIGINS` | backend | `http://localhost:5173`, `http://127.0.0.1:5173` |
| `AUK_COOKIE_SECURE` | backend | `false`. Set `true` for HTTPS. |
| `AUK_SESSION_TTL_SECONDS` | backend | `28800` (8 hours), absolute expiry |
| `AUK_SESSION_IDLE_TIMEOUT_SECONDS` | backend | `0` (idle timeout off) |
| `AUK_DEMO_PASSWORD` | seed command only | Unset. A random password is printed once. |
| `AUK_ENV` / `AUK_PRODUCTION` | seed command | Unset. `production` or true refuses seeding. |
| `VITE_API_BASE_URL` | frontend | Empty; browser calls same-origin `/api` |
| `DEV_PROXY_TARGET` | frontend dev server | `http://127.0.0.1:8000` |

## Scope

Phase A is the shell, health endpoint, and SQLite initialization. Phase B1 is the request table and the create, list, and detail endpoints. Phase B2 is the Create Request page. Phase B3 is the request list, search, filters, and detail page. Phase C1 is the assignment, note, status, and activity API. Phase C2 is the request-management screen and the assignee column on the list. Phase D1A is backend authentication and authorization. Phase D1B is the signed-in frontend and the three role portals. Phase D1C.1 is the follow-up API. Phase D1C.2 is the follow-up section on the request page. Reports are not in this phase. The API omits `clarification_note` for every role except staff, and the page does not render a note for those roles. See `docs/DECISIONS.md` and `HANDOFF.md`.
