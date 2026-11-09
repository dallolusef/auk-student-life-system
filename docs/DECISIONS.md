# Technical decisions (Milestone 0, Phase A)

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

- One SQLAlchemy `DeclarativeBase`. Phase A maps no tables, so there is no ticket schema.
- `DATABASE_URL` defaults to `backend/data/auk_student_life.db`. Relative SQLite paths are resolved from `backend/`, not the shell's current directory.
- `init_db()` creates the parent directory, opens the engine, runs `Base.metadata.create_all`, and sets `PRAGMA user_version = 0`. With no mapped tables, that write is what stores a real SQLite header. A zero-byte file would otherwise still count as an empty database.
- The FastAPI lifespan calls `init_db()` on startup. `python -m app.init_db` does the same thing without serving HTTP.
- `GET /api/health` runs `SELECT 1` and returns `database.status` of `ok` or `error`. The HTTP status stays 200 so the shell can show Connected together with the database status. `status` is `degraded` when the database check fails.
- A session dependency, `get_db`, exists for later phases. No route uses it yet.
- Tests set `DATABASE_URL` to a temporary file and reset the global engine after each test.

## What was deferred

- Inquiry, assignment, follow-up, and report models and screens
- Roles and authentication (no production auth in this phase)
- Playwright end-to-end tests (approved for later, not scaffolded)
- Deployment, MongoDB, Vercel, and any other hosted service
- Real student or university records, secrets, and credentials

GitHub Actions (`.github/workflows/ci.yml`) runs the backend tests and the frontend lint and build on Ubuntu. It does not deploy and does not use secrets.
