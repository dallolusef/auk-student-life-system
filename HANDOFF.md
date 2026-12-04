# Handoff — Milestone 0

Phase D1C.2 is the latest slice: follow-ups on the request detail page. Phase D1C.1 remains the follow-up API. Phase D1B, Phase D1A, Phase C2, Phase C1, Phase B3, Phase B2, Phase B1, and Phase A evidence are kept below. Verification for every phase was done on **Linux**, not macOS.

## Phase D1C.2 — request detail follow-ups

Date: 4 December 2026. Branch: `feature/d1c-follow-up-management`, added on top of `1411685875ed16f7d397704ec3ec58eae3e5229a`. Verification environment: **Linux** only (kernel 6.12.113+, x86_64, Python 3.12.3, Node.js v22.23.5, npm 10.9.9). Not run on macOS.

The request page shows follow-ups between Request Management and Activity History. Staff and student employees use the Phase D1C.1 routes. Students do not render the section and do not call those routes. The backend is still the authority. This phase does not change the database schema, does not open a pull request, and does not change `main`. Dashboard counters, the global follow-up queue, new routes, and reports were not started.

### What is done

- `frontend/src/lib/followups.ts` calls the request list, create, assignee directory, edit, complete, and cancel routes through `apiFetch`. It checks the JSON shape, keeps due dates as `YYYY-MM-DD` strings, and uses the server's `is_overdue` and `is_due_today` flags.
- Staff can view every follow-up on the request, add more than one, pick an assignee from `GET /api/follow-ups/assignees`, edit and reassign a pending row, complete it with a required note, and cancel it after an on-page confirmation. Student employees see only the rows the API returns, can complete a pending one, and do not get create, edit, reassign, cancel, or the assignee directory. Students see no follow-up text, note, count, or follow-up activity.
- Description, due date, and assignee are required. The description limit is 4000 and the completion note limit is 2000. A past due date is allowed. Completed and cancelled rows are read-only. A second click is ignored by a ref lock and the button is disabled. A failed save keeps the typed text. HTTP 409 and a mutation HTTP 404 refresh the list and the activity history and do not send the change again. A response that arrives after the request id or the signed-in user changes is ignored. Saving a follow-up increments `activityVersion` and does not reload the parent request.
- Activity accepts `followup_created`, `followup_edited`, `followup_completed`, and `followup_cancelled`. The spec text said `followup_updated`; the API writes `followup_edited`, and the page uses that name. `followup_id` may be missing, so older events still parse. The history line is `Follow-up #3 completed` (or created, edited, cancelled). It does not show the description or the note. A student response that includes a follow-up event is rejected.

### Verification evidence

Commands were run from this Linux machine:

`cd frontend && npm test` — 8 files, 90 tests, exit 0.

`cd frontend && npm run lint` — exit 0. The five warnings are the existing fast-refresh and `use-mobile` warnings. None are in the follow-up files.

`cd frontend && npm run build` — exit 0. TypeScript reported no errors. Vite reported the existing warning that the main chunk is larger than 500 kB.

`cd backend && .venv/bin/python -m pytest -o addopts= -q` — 161 passed, exit 0. The backend was not changed in this phase.

### Known limitations

- Verified on Linux only.
- There is no dashboard counter, no global follow-up queue, and no new sidebar item. The badge still reads **Phase D1B**.
- The page does not recompute overdue. It shows the flags from the last response.
- Reports and account administration are not in this phase.

### Next steps (not started)

Dashboard follow-up counters, the global queue, reports, and account administration. Do not treat those as started.

## Phase D1C.1 — backend follow-up management

Date: 4 December 2026. Branch: `feature/d1c-follow-up-management`, created from `bff7b75f495289ba1054d913267f8c87cfa49c3e` (`main`, merge of PR #8). Verification environment: **Linux** only (kernel 6.12.113+, x86_64, Python 3.12.3, Node.js v22.23.5, npm 10.9.9). Not run on macOS.

Phase D1C.1 adds `follow_ups`, schema version 4, and the follow-up routes. It does not modify `frontend/` source. It does not open a pull request and it does not change `main`.

### What is done

- `FollowUp` stores `Pending`, `Completed`, and `Cancelled`. Overdue, due today, and upcoming are computed from the due date and today's `Asia/Kuwait` calendar date. A pending follow-up due today is not overdue. Upcoming is pending and due from today through seven days ahead, including today.
- Staff can list, create, edit, complete, and cancel. A student employee sees and completes only follow-ups assigned to that account. Students receive HTTP 403. A student employee who asks for someone else's follow-up receives HTTP 404.
- Only an active staff or student-employee account can be assigned. Completion requires a note and records the account and the time. Completed and cancelled rows are not reopened. A conditional update (`WHERE status = 'Pending'`) returns HTTP 409 when the row is no longer pending, and that call does not write an event. The parent request status is unchanged.
- Activity types are `followup_created`, `followup_edited`, `followup_completed`, and `followup_cancelled`, each with `followup_id`. Event values are statuses or changed field names. Description text and completion notes are not copied into events. Staff see every follow-up event. Student employees see them only for follow-ups currently assigned to them. Students see none.
- Schema version 4. `_V3_VERSION` stays 3. A pre-version-4 file is copied to `*.d1c-premigration-*.db` only when it is actually migrated. `request_events` is rebuilt in the migration transaction so the event-type check can grow and `followup_id` can be added. Event ids, timestamps, actors, and values are preserved. `user_version` is never lowered.

### Verification evidence

Commands were run from this Linux machine.

`cd backend && .venv/bin/python -m pytest -o addopts= -q`

```text
155 passed in 28.43s
```

That is the previous 144 tests plus the follow-up API tests and the version-3-to-4 migration tests. Existing assertions on request activity keys, note privacy, filters, and schema version were kept. `SCHEMA_VERSION` is now 4, so tests that compare `PRAGMA user_version` to that constant expect 4.

`cd frontend && npm ci && npm test`

`npm ci` installed from the existing lockfile. Frontend source was not changed.

```text
Test Files  6 passed (6)
     Tests  76 passed (76)
  Duration  8.69s
```

### How to test this on macOS

These steps were not run on a Mac.

1. Install Python 3.12 with Homebrew, as in `README.md`, and put it on `PATH`.
2. From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m pytest -o addopts= -q
```

3. The suite uses temporary SQLite files. Do not point it at `backend/data/auk_student_life.db`.
4. Optional frontend regression, still without changing frontend source: `cd frontend && npm ci && npm test`.

### Known limitations

- Verified on Linux only. The macOS steps above were not executed here.
- At the end of D1C.1 the frontend activity parser accepted only `created`, `assignment_changed`, and `status_changed`. D1C.2 accepts the four follow-up event types for staff and student employees and still rejects them for students. `followup_id` is omitted from the API when it is null, so older events keep their keys.
- Reports, meetings, and account administration are not in this phase.
- Assignee eligibility is enforced by the API. SQLite does not check `users.is_active` from `follow_ups`.
- There is still no login rate limit.

### Review corrections

A later commit on this branch keeps a student employee's assignee check inside the completion `UPDATE`, validates bodies only after role and resource checks, rejects integers SQLite cannot store, and opens `BEGIN` before migration DDL so a failed rebuild rolls back. On this Linux machine, after those corrections:

`cd backend && .venv/bin/python -m pytest -o addopts= -q`

```text
161 passed in 21.17s
```

Not run on macOS. Frontend source was still not modified.

### Next steps

The request-detail follow-up section is Phase D1C.2, recorded above. Dashboard counters, the global queue, reports, and account administration were not started here.

## Phase D1B — frontend authentication and role-based portals

Date: 23 November 2026. Branch: `feature/d1b-frontend-auth`, created from `365fc8e350d079d7502718b8b2565b92433d312e` (`origin/main`, merge of PR #7). Verification environment: **Linux** only (kernel 6.12.113+, x86_64, Python 3.12.3, Node.js v22.23.4, npm 10.9.9). Not run on macOS.

Phase D1B adds a login page, an in-memory session, and staff, student-employee, and student views of the existing request screens. It does not modify `backend/`. It does not merge to `main`.

### What is done

- `AuthProvider` restores the session with `GET /api/auth/me` and shows **Checking your session** until that call finishes. Login posts `{"username","password"}`. Logout posts `POST /api/auth/logout` with `X-CSRF-Token`, then clears memory and returns to `/login`.
- `frontend/src/lib/api.ts` is the only `fetch`. It sends `credentials: "include"`. Unsafe methods attach `X-CSRF-Token` from memory. GET does not. An HTTP 401 on an authenticated call clears the session and opens `/login` with **Your session has expired. Sign in again.** Login and the initial `/me` check do not use that message.
- The CSRF token and the account object stay in React state and a module variable. Nothing is written to `localStorage` or `sessionStorage`. Passwords are not logged and are not shown on the page.
- Request and activity parsers accept the staff, student-employee, and student JSON shapes and copy only the keys that shape includes. A missing note or assignee is not filled in. The pages render from that result and from the role: staff keep assignment, status, the note, and actor lines; student employees keep the queue and assignment; students get **My requests**, create, status, and activity without an assignee, an actor, or a note.
- Wrong-role routes render **Not permitted**. HTTP 403 does the same. HTTP 404 stays **Request not found**. The sidebar badge reads **Phase D1B**.

### Verification evidence

Commands were run from this Linux machine.

`cd frontend && npm ci && npm test`

`npm ci` added 346 packages and reported 4 moderate vulnerabilities.

```text
Test Files  6 passed (6)
     Tests  73 passed (73)
  Duration  5.15s
```

The previous 55 frontend tests still pass, including create, list, detail, assignment, status, the note, and activity. The new tests cover login, invalid credentials, a network failure, session restoration from `/api/auth/me`, logout with the CSRF header, the unauthenticated redirect and return path, a mid-session 401, staff and student-employee and student navigation, 403 and 404, role-specific parsers that do not add missing fields, the CSRF header on mutations and its absence on GET, and the absence of web-storage writes.

`cd frontend && npm run lint` exited 0. oxlint reported the same five pre-existing warnings (`button.tsx`, `badge.tsx`, `use-mobile.ts`, `health-context.tsx`, `sidebar.tsx`). No new warning.

`cd frontend && npm run build` exited 0. `tsc -b` passed. Vite 8.3.6 transformed 2404 modules and built in 412ms. The JS chunk is 550.74 kB (gzip 174.08 kB). Vite warned that the chunk is over 500 kB. The CSS chunk is 73.25 kB.

`cd backend && .venv/bin/python -m pytest -o addopts= -q`

This image needed the `python3.12-venv` package before `python3 -m venv` could create `.venv`. After that, pip installed the pinned requirements and pytest reported:

```text
134 passed in 15.54s
```

That is the Phase D1A suite, unchanged. `git diff --stat origin/main -- backend` has no output.

Live check, still Linux. A new SQLite file was created with `DATABASE_URL` pointed at `backend/data/d1b-live.db`. `python -m app.seed_demo_accounts` created 9 accounts. `AUK_DEMO_PASSWORD` was set, so the command did not print a password. Uvicorn served `http://127.0.0.1:8000` and `npm run dev` served `http://127.0.0.1:5173` with the same-origin `/api` proxy. Headless Chrome signed in as `hessa.demo`, `samira.employee.demo`, and `layla.student.demo`. Staff created fictional request 1 and opened it (assignment, status, and the staff note were on the page, and activity said **Recorded by** without the raw `demo-system` string). The student employee opened that same request and saw assignment only. The student dashboard showed **My requests** and no Reports link. The student created fictional request 2 and the details page had status and activity, with no assignee, actor, note, or **Request Management**. A student `GET` of request 1 was HTTP 404. Screenshots:

- `/opt/cursor/artifacts/d1b-login.png`
- `/opt/cursor/artifacts/d1b-staff-details.png`
- `/opt/cursor/artifacts/d1b-student-employee-details.png`
- `/opt/cursor/artifacts/d1b-student-dashboard.png`
- `/opt/cursor/artifacts/d1b-student-details.png`

No password is in those images. The two fictional rows are in the gitignored SQLite file only.

### How to test this on macOS

These steps were not run on a Mac.

1. Install Python 3.12 and Node.js 22 with Homebrew, as in `README.md`, and put them on `PATH`.
2. From the repository root, in terminal 1:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
export AUK_DEMO_PASSWORD='use-a-throwaway-local-value'
python -m app.seed_demo_accounts
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. In terminal 2:

```bash
cd frontend
npm ci
npm test
npm run lint
npm run build
npm run dev
```

4. Open http://127.0.0.1:5173/ and sign in as `hessa.demo` with the throwaway password. Confirm the display name and **Staff**, create a fictional request, assign it, save a note, and change the status. Log out.
5. Sign in as `samira.employee.demo`. Confirm there is no **Create Request** link. Open a request and confirm assignment is present and status and the note are absent. Log out.
6. Sign in as `layla.student.demo`. Confirm **My requests**, create a fictional request, and open it. Confirm there is no assignee, no actor line, no note, and no **Request Management**. Open `/reports` and confirm **Not permitted**.
7. Do not commit the password or paste it into a screenshot.

### Known limitations

- Verified on Linux only. The macOS steps above were not executed here.
- No Microsoft sign-in, password reset, account administration, or rate limit. Those remain backend limitations from Phase D1A.
- Refreshing the tab calls `/api/auth/me` again. The CSRF token is not stored in the browser, so a full reload is what restores it.
- Reports and Settings stay placeholders. This phase does not add follow-ups, meetings, or new categories.
- oxlint still exits 0 with the five Phase A warnings. `npm ci` reported 4 moderate vulnerabilities. The production JS chunk is still over Vite's 500 kB warning.
- `backend/` was not modified. `main` was not updated by this branch.

### D1B correction — student identity

A signed-in student no longer types a name, student id, or contact. Those values are copied from the account (`display_name`, `student_id`, `student_email`). A create body that includes any of them is HTTP 422 and stores nothing. A student with either identity column null receives HTTP 409 and stores nothing. Staff intake is unchanged. Schema version 3 adds the nullable columns and unique indexes, with a `*.d1b-premigration-*.db` copy only when the file is not already version 3. Existing requests and activity rows are not rewritten. The demo seed fills Layla and Omar with fictional `example.com` identities and does not change an existing password unless `--reset-passwords` is used.

On this Linux machine, after the correction: `pytest -o addopts= -q` reported `144 passed in 21.41s`. `npm test` reported `76 passed` in `6.17s`. `npm run lint` exited 0 with the same five warnings. `npm run build` exited 0; the JS chunk is 553.10 kB (gzip 174.65 kB).

### Next steps (not started)

Follow-ups, reports, and any account-administration UI. Do not start those in this branch.

## Phase D1A — backend authentication and authorization

Date: 23 November 2026. Branch: `feature/d1a-backend-auth`, created from `97a8ad24386c70c64aa91f5a91cce207cc422d17` (`origin/main`, merge of PR #6). Verification environment: **Linux** only (kernel 6.12.113+, x86_64, Python 3.12.3). Not run on macOS.

Phase D1A adds `users`, `sessions`, and `requests.owner_user_id`, replaces the activity actor check that allowed only `demo-system`, and requires a server session on every `/api/requests` route. It does not modify `frontend/`. It does not open a pull request and it does not change `main`.

### What is done

- `POST /api/auth/login`, `POST /api/auth/logout`, and `GET /api/auth/me`. The session cookie is `auk_session` (HttpOnly, `SameSite=Lax`, `Path=/`, `Secure` only when `AUK_COOKIE_SECURE` is true). The database stores a SHA-256 digest of the cookie. Login and `/me` return the CSRF secret. Passwords are argon2id hashes from `argon2-cffi`.
- Staff, student employees, and students are enforced with separate response models. Students do not receive `clarification_note`, assignee labels, or another student's rows (HTTP 404, same body as a missing id). Student employees can assign and cannot change status or the note. The note field is absent from their JSON, not null.
- Staff may create an unowned intake row. Student employees may not create. Students own the row they create. Client `owner_user_id` and actor fields are HTTP 422.
- Schema version 2. A version 1 `request_events` table is rebuilt in the migration transaction because its actor check cannot be altered. Historical rows stay `demo-system`. New events record the signed-in user. `user_version` is never lowered. Startup does not create accounts. `python -m app.seed_demo_accounts` creates fictional demo accounts and is refused when `AUK_ENV=production` or `AUK_PRODUCTION` is true.
- `GET /api/health` stays public. Interactive docs stay public. There is no rate limit.

### Verification evidence

Commands were run from this Linux machine, from `backend/` unless noted.

`git fetch origin` then `git rev-parse origin/main` printed `97a8ad24386c70c64aa91f5a91cce207cc422d17`.

`.venv/bin/python -m pytest -q` exited 0. `backend/pytest.ini` already sets `addopts = -q`, so this extra `-q` prints only progress marks. Those marks are 134 tests. The same suite with the summary visible:

`.venv/bin/python -m pytest -o addopts= -q`

```text
134 passed in 14.88s
```

That includes the previous request, health, database, and migration tests, now signed in as a fictional staff account where the route requires it, plus the new auth, seed, and version-1 migration tests. Assertions on status codes, filters, note privacy inside activity, and the no-op rules were kept. Actor assertions on new API events now expect the signed-in username instead of `demo-system`. Historical `demo-system` rows are covered by the migration tests.

Live check, still Linux. A copy of a version 1 SQLite file with one fictional request (assigned to Fay, actor `demo-system`) was migrated by `init_db`. `PRAGMA user_version` became 2. The row stayed assigned to Fay with `owner_user_id` null. Both events stayed `demo-system` / `system` / null `actor_user_id`. `users` was empty until `python -m app.seed_demo_accounts`, which created 9 accounts and printed a random password once. That password is not recorded here. Uvicorn then served `http://127.0.0.1:8000` with `DATABASE_URL` pointed at that file.

curl, with a cookie jar, showed: health 200 without a cookie; `GET /api/requests` 401 without a cookie; wrong password 401 `Invalid username or password.`; staff login 200 with `Set-Cookie` containing HttpOnly, `SameSite=lax`, `Path=/`, and no `Secure` (because `AUK_COOKIE_SECURE` was unset); `/api/auth/me` 200; staff detail of the historical row included the note and a null owner; staff activity showed `demo-system`; status without `X-CSRF-Token` was 403; status with the token was 200 and kept the note; `Origin: http://evil.example` was 403; the student login omitted `staff_label`; the student received 404 for the historical row and an empty list; the student create returned 201 without `clarification_note` or `assigned_to`; the student employee received the historical row without the note key, received 403 for status, and received 200 when assigning `Hessa` (display name `Hessa Demo`, note key still absent); allowed CORS origin echoed `http://127.0.0.1:5173` with credentials true; the other origin did not receive `access-control-allow-origin`; staff logout was 204 and cleared the cookie; `/me` with that jar was then 401. Cookie values and the CSRF token were redacted in the notes for this check.

`git diff --stat origin/main -- frontend` is empty.

### How to test this on macOS

These steps were not run on a Mac.

1. Install Python 3.12 with Homebrew, as in `README.md`, and put it on `PATH`.
2. From the repository root:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pytest
python -m app.seed_demo_accounts
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. Copy the password the seed command prints. Do not commit it. In another terminal, run the curl examples in `README.md` under Authentication, using `hessa.demo`, then `layla.student.demo`, then `samira.employee.demo`.
4. Confirm a student `GET` of a staff-created or historical id is 404, a student-employee status PATCH is 403, and the note key is absent from that employee's JSON.
5. Open the Phase C2 frontend (`npm ci` and `npm run dev` in `frontend/`). Health can show Connected. Creating or opening a request returns an error because those calls are now HTTP 401. That is expected until a frontend auth phase.
6. Set `AUK_COOKIE_SECURE=true` only if you terminate TLS in front of the API. Leave it false for `http://127.0.0.1`.

### Known limitations

- Verified on Linux only. The macOS steps above were not executed here.
- No rate limit and no lockout on login.
- No password reset, no account-administration API, and no multi-factor step.
- Login rotates only the presented session. Other devices stay signed in until expiry or their own logout.
- Idle timeout is off unless `AUK_SESSION_IDLE_TIMEOUT_SECONDS` is set.
- `/docs`, `/redoc`, and `/openapi.json` are unauthenticated.
- Activity rows are append-only because the API has no update or delete route. There is no SQLite trigger blocking a direct `UPDATE`.
- The Phase C2 UI does not log in and will receive 401 on `/api/requests`.
- Demo accounts are local-development-only and exist only after the seed command. Do not point that command at a production file. `AUK_ENV=production` or `AUK_PRODUCTION=true` makes it refuse.
- Staff creation of unowned requests, and the decision that student employees cannot create, need Yousef's confirmation. Students do not see assignee names. Student employees see assignee labels and the actor username, not the note.

### Decisions for Yousef

- Staff may still create an unowned intake request. Student employees may not create.
- Students see status changes on their own requests and do not see who the request is assigned to.
- `assigned_to` remains the six labels. Accounts attach through `users.staff_label` instead of replacing the column.

### Next steps (not started)

A frontend phase that logs in, stores nothing but the CSRF token in script-readable memory, and sends `X-CSRF-Token` on PATCH and POST. Follow-ups and reports stay deferred.





## Phase C2 — request management screen

Date: 22 November 2026. Branch: `feature/m0-phase-c2-request-management-ui`, created from `bf99c975d7e7744294951240bc6cb5de1661082a` (`origin/main`, merge of PR #5). Verification environment: **Linux** 6.12.113+ x86_64, Python 3.12.3, Node.js v22.23.4, npm 10.9.9. Not run on macOS.

Phase C2 puts assignment, status, one internal note, and activity history on the existing request page, and adds an **Assigned To** column on the list. It does not change `backend/`. It does not authenticate. The note is not hidden from the API.

### What is done

- `frontend/src/lib/requests.ts` is the only place that calls `PATCH /api/requests/{id}/assignment`, `PATCH /api/requests/{id}/note`, `PATCH /api/requests/{id}/status`, and `GET /api/requests/{id}/activity`. Assignee names and statuses are the existing constants, extended with `REQUEST_ASSIGNEES`. Responses are checked the same way as the older request reads. A 422 body becomes a short message. Network failures and HTTP 404 are separate errors.
- `/requests/:id` keeps its layout and adds **Request Management** and **Activity History**. Each control has a label, a Save button, a disabled pending label, and an `aria-live` message. Assigning an unassigned New request shows **In Progress** from the PATCH response. Reassignment does not change that status. The note counter is `length / 2000`, and a longer value is not sent. **Clear note** saves `null`. An unsaved note stays put when another save returns or when a save fails.
- Activity is oldest first, with a readable description, previous and new values when present, and the same UTC timestamp as the rest of the page. `demo-system` is shown as **Recorded by demo system**. The note text is not in the list. One activity GET follows each successful save. The request object comes from the PATCH body.
- `/requests` adds **Assigned To**. Null is **Unassigned**. Search, category, status, paging, and row navigation are unchanged. There is no assignee filter.
- The sidebar badge says **Phase C2**. No new npm package.

### Verification evidence

Commands were run from this Linux machine.

`cd frontend && npm ci && npm run test -- --run`

`npm ci` added 346 packages and reported 4 moderate vulnerabilities.

```text
Test Files  5 passed (5)
     Tests  55 passed (55)
  Duration  4.67s
```

The previous 35 frontend tests still pass. The 20 new tests cover the assignee options, a loaded assignment, assignment, reassignment, the automatic In Progress status, clearing an assignee, status updates, note save and clear, the 2000-character counter and blocked save, activity text, an empty activity list, an activity retry, 422, network, and 404 failures that keep the note, a second click while a save is pending, and the list assignee column.

`cd frontend && npm run lint` exited 0. oxlint reported the same five pre-existing warnings (`badge.tsx`, `button.tsx`, `use-mobile.ts`, `health-context.tsx`, `sidebar.tsx`). No new warning, and no error.

`cd frontend && npm run build` exited 0. `tsc -b` passed. Vite 8.3.6 transformed 2399 modules and built in 355ms. The JS chunk is 532.02 kB (gzip 168.73 kB). Vite warned that the chunk is over 500 kB. The CSS chunk is 73.04 kB.

`cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m pytest`

`python3 -m venv` needed the `python3.12-venv` apt package on this machine. After that, pip installed the pinned requirements and pytest reported:

```text
........................................................................ [ 63%]
..........................................                               [100%]
114 passed in 2.45s
```

That is the Phase C1 suite, unchanged. `git diff --stat origin/main -- backend` has no output.

Uvicorn was started with `.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000` against a new `backend/data/auk_student_life.db`. `npm run dev` served http://127.0.0.1:5173/. Three fictional requests were created through `POST /api/requests`. Request 2 was assigned to Hessa, which returned `In Progress`, given a trimmed note, reassigned to Nouriah without a status change, then set to `Awaiting Student Response`. Request 3 was assigned to Fay. Request 1 stayed unassigned. `GET /api/requests/2/activity` returned five rows, oldest first, actor `demo-system`, and did not contain the note. The list through the Vite proxy showed Fay, Nouriah, and null.

Headless Chrome on Linux opened `/requests/2` and `/requests`. The management card showed Nouriah, Awaiting Student Response, the note, `51 / 2000`, and the access hint. The activity card showed the five descriptions and **Recorded by demo system**, and not the raw actor string or the note. The desktop table had an **Assigned To** column with Fay, Nouriah, and Unassigned. At 390px the same values were on the cards. A further click on request 1 chose Mohammed and **Save assignment**. The API then returned `assigned_to` `Mohammed` and `status` `In Progress`, and the page showed the success text plus the new activity rows. Screenshots:

- `/opt/cursor/artifacts/c2-request-management.png`
- `/opt/cursor/artifacts/c2-activity-history.png`
- `/opt/cursor/artifacts/c2-requests-list.png`
- `/opt/cursor/artifacts/c2-requests-list-mobile.png`

Those three rows are in the gitignored SQLite file only.

### How to test this on macOS

These steps were not run on a Mac. They match the Linux check.

1. Install Python 3.12 and Node.js 22 with Homebrew, as in `README.md`, and put them on `PATH`.
2. From the repository root, in terminal 1:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

3. In terminal 2:

```bash
cd frontend
npm ci
npm run dev
```

4. Open http://127.0.0.1:5173/requests/new and submit two fictional requests. Do not use a real name, ID, or contact.
5. Open http://127.0.0.1:5173/requests. Confirm **Assigned To** says **Unassigned**, then search, filter, and page as before.
6. Open the first row. Choose **Hessa**, then **Save assignment**. Confirm the status becomes **In Progress** without leaving the page, and that **Activity History** shows the assignment and the status change, labeled **Recorded by demo system**.
7. Choose **Nouriah** and save. Confirm the status stays **In Progress** and the history says **Reassigned from Hessa to Nouriah**.
8. Type a short note, confirm the counter, and **Save note**. Confirm the history does not show that sentence. Set the status to **Resolved** and confirm the note is still in the textarea.
9. **Clear note**, then try a note of more than 2000 characters and confirm **Save note** does not send it.
10. Stop uvicorn and save again. Confirm the error appears and the textarea is unchanged. `/requests/99999` shows **Request not found**.

### Known limitations

- Verified on Linux only. The macOS steps above were not executed here.
- The note, assignment, and status routes are still open to any caller. The on-screen hint is not access control, and the list's choice to omit the note is not either.
- oxlint still exits 0 with the five Phase A warnings. `npm ci` reported 4 moderate vulnerabilities.
- The production JS chunk is 532.02 kB, over Vite's 500 kB warning.
- No pull request was opened. `main` was not updated. `backend/` was not modified.

### Next steps (not started)

Follow-ups, reports, and authentication. Role checks belong on the server, including inside `apply_request_filters` and in front of these PATCH routes, before any deployment.



## Phase C1 — request assignment, notes, status, and activity

Date: 22 November 2026. Branch: `feature/m0-phase-c1-request-management-api`, created from `e15df66f2e81d409c36cc6f85e46bdb1d2f26bb9` (`origin/main`, merge of PR #4). Verification environment: **Linux** 6.12.113+ x86_64, Python 3.12.3, Node.js v22.23.4, npm 10.9.9. Not run on macOS.

Phase C1 lets a local caller assign a fictional request, keep one staff note, change status, and read an append-only history. It does not modify `frontend/`. It does not authenticate. The mutation routes are a demo only and must be protected before any deployment.

### What is done

- `assigned_to` is optional and defaults to null. The only allowed names are `Hessa`, `Fay`, `Zainah Zakarneh`, `Anas`, `Mohammed`, and `Nouriah`, defined once as `RequestAssignee`. Pydantic and a database `CHECK` both reject anything else. These names are not accounts.
- `clarification_note` is one optional text field, maximum 2000 characters after trim. Blank values become null. Note edits are not stored in the activity history.
- Assigning an unassigned `New` request also sets `In Progress` and writes both events in one transaction. Reassignment keeps status and the note. Unassigning keeps status. No other status changes automatically. Sending the current assignee, status, or normalized note does not write an event and does not change `updated_at`.
- Status may be set to any of the five existing values. `Resolved` does not require a note.
- `request_events` is append-only: `created`, `assignment_changed`, and `status_changed`. `actor` is always `demo-system`, a label for this process, not a signed-in user. `GET /api/requests/{id}/activity` returns `{"items","total"}`, oldest first.
- `POST /api/requests` still accepts only the six Phase B1 fields. `RequestRead` now includes `assigned_to` and `clarification_note`.
- Startup migrates an existing SQLite file in place. It does not drop `requests`. It copies a pre-C1 file once, beside the original, before altering it. `PRAGMA user_version` is no longer forced back to 0. Version 1 means this step has run. Details are in `docs/DECISIONS.md`.

### Verification evidence

Commands were run from this Linux machine.

`cd backend && .venv/bin/python -m pytest`

```text
........................................................................ [ 63%]
..........................................                               [100%]
114 passed in 2.25s
```

`cd backend && .venv/bin/python -m pytest --collect-only -q`

```text
tests/test_db.py: 7
tests/test_health.py: 3
tests/test_migration.py: 3
tests/test_request_management.py: 55
tests/test_requests.py: 46
```

The previous 56 tests still pass (7 database, 3 health, 46 request). Three assertions changed because the response and the schema grew, not because the old behavior was dropped:

- `test_create_request_returns_201` now expects `assigned_to` and `clarification_note` on the JSON object. Both are null after create.
- `test_init_db_creates_sqlite_file_and_requests_table` now expects the `request_events` table, the two new columns, and `PRAGMA user_version` 1. A fresh file does not get a premigration copy.
- `test_init_db_is_idempotent` expects both tables and version 1 after a second init.

The new tests cover each demo name, rejected names (case, spaces, unknown strings, non-strings), the New-to-In-Progress pair of events, reassignment keeping status and the note, unassignment, assignment of a non-New request, same-value no-ops, note trim, clear, 2000/2001 characters, every status, invalid status, `updated_at`, 404 on each new route, missing and extra fields, activity order and contents, the absence of note text, POST still rejecting `assigned_to`, `clarification_note`, and `status`, list and detail with the new fields, and a B3-era SQLite file migrated twice.

`cd frontend && npm ci && npm test && npm run build`

`npm ci` added 346 packages and audited 353. It reported 4 moderate vulnerabilities. `npm test` (Vitest):

```text
Test Files  5 passed (5)
     Tests  35 passed (35)
  Duration  4.16s
```

`npm run build` exited 0. `tsc -b` passed. Vite 8.3.6 transformed 2399 modules and built in 356ms. It warned that the JS chunk is 519.11 kB, the same size reported for Phase B3.

`git diff --stat origin/main -- frontend` produced no output. `frontend/` was not edited.

Uvicorn was started with `DATABASE_URL` pointed at a copy of a SQLite file built with the pre-C1 `requests` table and two fictional rows. The untouched original stayed at `PRAGMA user_version` 0 and had no `assigned_to` column. Startup wrote `live.c1-premigration-20261122T101307178909Z.db` beside the copy, then migrated the copy. Before any new request, both old rows were still there, the new columns were null, `user_version` was 1, and each old row had one `created` event at its original `created_at` with actor `demo-system`.

`curl -si -X POST http://127.0.0.1:8000/api/requests -H 'Content-Type: application/json' -d '{"student_name":"Fictional Student Three","student_id":"00033333","student_contact":"third.student@example.test","category":"Student Activities & Events","subject":"Question about a fictional club fair","description":"Fictional inquiry used to exercise assignment, a staff note, and status. No real student is involved."}'`

```text
HTTP/1.1 201 Created
content-type: application/json

{"id":3,"student_name":"Fictional Student Three","student_id":"00033333","student_contact":"third.student@example.test","category":"Student Activities & Events","subject":"Question about a fictional club fair","description":"Fictional inquiry used to exercise assignment, a staff note, and status. No real student is involved.","status":"New","assigned_to":null,"clarification_note":null,"created_at":"2026-11-22T10:13:31.830223Z","updated_at":"2026-11-22T10:13:31.830223Z"}
```

A POST that also sent `assigned_to`, `clarification_note`, and `status` returned HTTP 422 `extra_forbidden` for all three.

`curl -si -X PATCH http://127.0.0.1:8000/api/requests/3/assignment -H 'Content-Type: application/json' -d '{"assigned_to":"Hessa"}'`

```text
HTTP/1.1 200 OK
content-type: application/json

{"id":3,"student_name":"Fictional Student Three","student_id":"00033333","student_contact":"third.student@example.test","category":"Student Activities & Events","subject":"Question about a fictional club fair","description":"Fictional inquiry used to exercise assignment, a staff note, and status. No real student is involved.","status":"In Progress","assigned_to":"Hessa","clarification_note":null,"created_at":"2026-11-22T10:13:31.830223Z","updated_at":"2026-11-22T10:13:31.854580Z"}
```

Reassigning to `Fay` kept `In Progress`. The trimmed note `Fictional staff note about the club fair.` was stored. Status `Awaiting Student Response` kept the note. Sending that same status again returned the same `updated_at` (`2026-11-22T10:13:31.880270Z`). Unassigning with `{"assigned_to":null}` left the status at `Awaiting Student Response`.

`curl -si http://127.0.0.1:8000/api/requests/3/activity`

```text
HTTP/1.1 200 OK

{"items":[{"id":3,"request_id":3,"event_type":"created","previous_value":null,"new_value":"New","actor":"demo-system","created_at":"2026-11-22T10:13:31.830223Z"},{"id":4,"request_id":3,"event_type":"assignment_changed","previous_value":null,"new_value":"Hessa","actor":"demo-system","created_at":"2026-11-22T10:13:31.854580Z"},{"id":5,"request_id":3,"event_type":"status_changed","previous_value":"New","new_value":"In Progress","actor":"demo-system","created_at":"2026-11-22T10:13:31.854580Z"},{"id":6,"request_id":3,"event_type":"assignment_changed","previous_value":"Hessa","new_value":"Fay","actor":"demo-system","created_at":"2026-11-22T10:13:31.864114Z"},{"id":7,"request_id":3,"event_type":"status_changed","previous_value":"In Progress","new_value":"Awaiting Student Response","actor":"demo-system","created_at":"2026-11-22T10:13:31.880270Z"},{"id":8,"request_id":3,"event_type":"assignment_changed","previous_value":"Fay","new_value":null,"actor":"demo-system","created_at":"2026-11-22T10:13:31.893672Z"}],"total":6}
```

The note sentence is not in that body. `hessa`, `Closed`, a missing `assigned_to`, and a 2001-character note were HTTP 422. Each new route returned `{"detail":"Request not found"}` for id 99999. Assigning `Zainah Zakarneh` to the migrated row id 1 moved it from `New` to `In Progress` and left `created_at` at `2026-01-15T08:30:00Z`. Row 2 was unchanged.

### Known limitations

- Verified on Linux only.
- The mutation routes and the activity route are unauthenticated. Staff-only access is not enforced. They must not be deployed until Entra ID and server-side role checks protect them.
- `RequestRead`, including the list, returns `clarification_note`. Activity does not. The list screen still does not show the note, and that is not access control.
- A fresh database and a migrated database enforce the same assignee list and note length, but the `CHECK` is a named table constraint on a fresh file and a column constraint on a migrated file. New columns are appended on a migrated file and appear before the timestamps on a fresh file.
- Activity is the full history. This phase does not page it. `actor` is a fixed demo label.
- `npm ci` reported 4 moderate vulnerabilities. The production JS chunk is still about 519 kB.
- No pull request was opened. `main` was not updated.

### Next steps (not started)

The screens that call these routes, follow-ups, reports, and authentication. Role checks belong on the server, including inside `apply_request_filters`.





## Phase B3 — request list, search, and read-only detail

Date: 9 November 2026. Branch: `feature/m0-phase-b3-request-list`, created from `11750e5d8472b174a3bff63e0c0308ab9af5ee12` (`origin/main`, merge of PR #3). Verification environment: **Linux** 6.12.113+ x86_64, Python 3.12.3, Node.js v22.23.4, npm 10.9.9. Not run on macOS.

Phase B3 lists fictional requests and opens one record. It does not assign requests, change status, add notes, or authenticate. The database schema is unchanged.

### What is done

- `GET /api/requests` takes optional `q`, `category`, and `status`. They combine with AND. `total` counts the filtered rows. Pagination and newest-first ordering are unchanged. The JSON shape is still `{items, total, limit, offset}`, and each item is still a full record.
- `q` is trimmed. A blank term is ignored. More than 200 characters after trimming is HTTP 422. Matching is a case-insensitive substring of subject, student name, or student ID. `%`, `_`, and `\` are literal. Searching `000123` matches student ID `00012345`.
- `apply_request_filters` is the single query builder. A future role rule belongs there and is not implemented.
- `/requests` replaces the placeholder: search, category, status, previous/next, and `Showing X–Y of Z`. Filters and page are URL query params. A filter change returns to page 1. Bad category, status, page, or an over-long `q` is ignored and is not sent. Desktop uses a table. At 390px the same rows are cards. Contact and description are not on the list.
- `/requests/:id` is read-only. A non-numeric id shows **Request not found** and does not call the API. **Back to requests** keeps the list query when the row was opened from the list.
- `frontend/src/components/ui/table.tsx` is shadcn table source. No new runtime dependency.

### Verification evidence

Commands were run from this Linux machine.

`cd backend && .venv/bin/python -m pytest`

```text
........................................................                 [100%]
56 passed in 1.34s
```

The previous 43 tests still pass. The 13 new tests cover an unfiltered page, search by subject, name, and id, case and partial matches, trimmed and blank terms, literal `%` `_` and `\`, the 200/201 character limit, valid and invalid category, valid and invalid status, AND filters, filtered totals and pages, newest-first order, leading-zero ids, and SQL-like text treated as a literal.

`cd frontend && npm test`

```text
Test Files  5 passed (5)
     Tests  35 passed (35)
  Duration  4.36s
```

The previous 17 tests still pass, including Create Request, the dashboard, and health. The new tests cover the list columns, hidden contact and description, loading, empty, no-results with clear, error and retry, query params, page reset, previous/next bounds, URL restore, malformed params, back/forward, row navigation, detail fields, 404, a non-numeric id, and the back link.

`cd frontend && npm run lint` exited 0. oxlint reported the same five pre-existing warnings (`button.tsx`, `badge.tsx`, `use-mobile.ts`, `sidebar.tsx`, `health-context.tsx`). No new warning, and no error.

`cd frontend && npm run build` exited 0. `tsc -b` passed. Vite 8.3.6 transformed 2399 modules and built in 375ms. It warned that the JS chunk is 519.11 kB.

`git diff origin/main -- backend/app/models.py` produced no output.

Uvicorn was started with `uvicorn app.main:app --host 127.0.0.1 --port 8000`, and `npm run dev` served http://127.0.0.1:5173/. `curl` created 25 fictional requests (names `Fictional Student 01` through `Fictional Student 25`, student IDs with leading zeros, one id `00012345`). `GET /api/requests?q=000123` returned that one row.

Headless Chrome on Linux then checked the app: the desktop table, search `000123` (one row, contact not shown), browser back and forward, refresh with `q` in the URL, category and status filters including a no-results clear, previous/next bounds, opening a row, the detail fields, a missing id, and a non-numeric id. At 390px the table wrapper computed `display: none` and the cards computed `display: flex`. Screenshots from that pass:

- `/opt/cursor/artifacts/b3-list-desktop.png`
- `/opt/cursor/artifacts/b3-list-filtered-desktop.png`
- `/opt/cursor/artifacts/b3-list-mobile.png`
- `/opt/cursor/artifacts/b3-detail-desktop.png`
- `/opt/cursor/artifacts/b3-detail-mobile.png`
- `/opt/cursor/artifacts/b3-detail-404.png`

Those 25 rows are in the gitignored SQLite file only.

### Known limitations

- Verified on Linux only.
- Hiding contact and description on the list is not access control. Any caller can still read the full JSON. There is no sign-in.
- oxlint still exits 0 with the five Phase A warnings. `npm ci` reported 6 vulnerabilities (2 low, 4 moderate), the same count as Phase B2.
- The production JS chunk is about 519 kB, over Vite's 500 kB warning.
- No pull request was opened. `main` was not updated.

### Next steps (not started)

Status changes, assignment, follow-ups, reports, and authentication. Role scoping, when it is approved, belongs in `apply_request_filters`. New columns need a non-destructive migration tool such as Alembic.



## Phase B2 — create request page

Date: 9 November 2026. Branch: `feature/m0-phase-b2-create-request-ui`, created from `48871ec4de3f026ca4ad60591c9074e2571e4157` (`origin/main`, merge of PR #2). Verification environment: **Linux** 6.12.113+ x86_64, Python 3.12.3, Node.js v22.23.4, npm 10.9.9. Not run on macOS.

Phase B2 adds a responsive Create Request screen in the existing shell. It posts fictional requests to the Phase B1 `POST /api/requests` endpoint. It does not list requests, assign them, change status, or modify `backend/`.

### What is done

- Route `/requests/new`, linked as **Create Request** in the sidebar. `/requests` stays the list placeholder. That nav item is an exact match, so it does not stay active on the create page.
- Desktop layout is two columns. The main column is Student Information, Request Details, and Submit. The side column is Request Guidelines, required-field rules, and a fictional-data notice. Below the `lg` breakpoint the columns stack, form first.
- Fields match `RequestCreate`: `student_name` (200), `student_id` (32, text), `student_contact` (254), `category` (the six labels), `subject` (200), `description` (4000). The JSON body is only those six keys.
- Empty and whitespace-only values are rejected before the request is sent. Maximum lengths are checked after trimming. Errors use `aria-invalid` and `aria-describedby`. A 422 body is mapped onto fields when `loc` names one. Network failures keep the typed values. The submit control is disabled while the request is in flight, and a lock ignores a second submit. Success shows the returned id and status, and **Create another request** is what clears the form.
- Accent color is the burgundy `--primary` / `--sidebar-primary` token. Cards stay white. Icons are `lucide-react`. New shadcn source files: `field`, `select`, `textarea`, and `label`.
- Frontend tests use Vitest, React Testing Library, and jsdom. There was no frontend test runner before this phase.

### Verification evidence

Commands were run from this Linux machine.

`cd frontend && npm test`

```text
Test Files  3 passed (3)
     Tests  17 passed (17)
  Duration  3.71s
```

`cd frontend && npm run lint` exited 0. oxlint reported warnings only, in the same pre-existing files as Phase A (`button.tsx`, `badge.tsx`, `sidebar.tsx`, `use-mobile.ts`, `health-context.tsx`). No new warning, and no error.

`cd frontend && npm run build` exited 0. `tsc -b` passed. Vite 8.3.6 transformed 2395 modules and built in 455ms. It warned that the JS chunk is 500.62 kB.

`cd backend && .venv/bin/python -m pytest`

```text
...........................................                              [100%]
43 passed in 0.70s
```

`git diff --stat origin/main -- backend` produced no output.

Uvicorn was already covering Phase B1. For this check it was started again with `uvicorn app.main:app --host 127.0.0.1 --port 8000`, and `npm run dev` served http://127.0.0.1:5173/. `curl` through the Vite proxy returned the health JSON with `database.status` `ok`.

Headless Chrome on Linux submitted a fictional request from the Create Request page. The browser sent only the six fields. The response was HTTP 201:

```json
{"id":1,"student_name":"Fictional Student","student_id":"00012345","student_contact":"fictional.student@example.test","category":"General Student Life Inquiries","subject":"Question about a campus club fair","description":"Fictional inquiry used to verify the create request page. No real student is involved.","status":"New","created_at":"2026-11-09T11:23:44.137141Z","updated_at":"2026-11-09T11:23:44.137141Z"}
```

The page showed request ID 1 and status New. The same pass confirmed all six categories, the dashboard heading, and **Database ok**. At 390px the form and the side notes stacked (`left` 16 for both, second block below the form). Later screenshot checks created additional fictional rows (ids 2–4). Those rows are in the gitignored SQLite file only.

### Known limitations

- Verified on Linux only.
- The request list, assignment, follow-up, status changes, reporting, and authentication are still absent.
- oxlint still exits 0 with the Phase A warnings. `npm audit` still reports the same 6 issues under the `shadcn` CLI package.
- The production JS chunk is just over Vite's 500 kB warning threshold.
- No pull request was opened.

### Next steps (not started)

The request list screen, still with fictional data. Status transitions, assignment, follow-ups, reports, and authentication are separate work and are not part of B2.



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
