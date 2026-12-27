# Test report

Run date: 2026-12-27.

## Automated checks

- `cd backend; .venv\Scripts\python -m pytest -q --ignore=test_db.py`: **62 passed** on the latest run, including production admin provisioning coverage. The separate `test_db.py::test_connection` check was attempted earlier; it failed because the configured PostgreSQL host timed out (`WinError 121`).
- `python -m compileall -q app migrations`: passed.
- `python -m alembic heads` / `python -m alembic history`: one baseline revision, `45007ed44a6d`, at head.
- `cd frontend; npm run lint`: passed (React Hooks rules), including the admin dashboard.
- `cd frontend; npm run build`: passed (`tsc` and Vite production build), including the admin dashboard.
- `npm audit --omit=dev --audit-level=high`: passed; no production dependency vulnerabilities reported.
- Profile retrieval and display-name update are covered by the signup/API test; frontend profile and mobile navigation are type/build/lint checked.

`npm run lint` passes with the React Hooks rules enabled. The frontend build emits Rolldown `[MODULE_LEVEL_DIRECTIVE]` warnings for upstream `"use client"` directives in dependencies; no frontend component-test suite is configured.

Migration tests cover an empty database, a complete existing schema with a retained user row, and safe refusal of a partial schema without deleting its existing user row. A separate check ran the baseline against a disposable copy of the existing SQLite database and confirmed row counts remained unchanged in all eight application tables.

## Runtime checks

Browser theme behavior, analytics rendering, and WebSocket readiness were checked during the preceding audit. Backend health, match detail, replay, and same-origin Vite proxy were also verified then. Browser/runtime checks were not repeated after the latest centralized API-client and migration changes.

For the 2026-12-26 admin and integration verification, source inspection confirmed every frontend API request path has a corresponding FastAPI route. Backend tests cover the API contracts and fan/admin authorization. A live Chrome walkthrough against the user's running Vite server confirmed the match page renders both innings' scorecards, fall of wickets, partnerships, over-by-over summaries, recent deliveries, and score analytics. The leaderboard route and sign-in page rendered; the leaderboard had no entries, and unauthenticated chat redirected to sign-in. `http://localhost:8000/api/health` returned `{"status":"ok"}`. Admin dashboard visual behavior was not checked in a signed-in admin session.

On 2026-12-27, Docker Engine and Compose were installed in Ubuntu 22.04 on WSL 2. `docker compose up -d --build` built the backend and frontend images and started PostgreSQL, Redis, backend, frontend, and Nginx. All five containers reported healthy; `http://localhost/` returned HTTP 200 and `/api/health` returned `{"status":"ok"}`. Initial startup exposed a missing `asyncpg` dependency used by Alembic; it was added to `backend/requirements.txt`, and the rebuilt backend became healthy.

The earlier 20-VU baseline passed 4,780/4,780 checks with WebSocket connection p95 of 136 ms. The 50-VU script now starts at the current ball sequence and requires live events with timestamps. Its first run found that generated live events omitted `createdAt`; this was fixed and covered by a simulator test. The corrected 50-VU, 30-second run passed **2,057/2,057 checks**, recorded **757 live-ball samples**, measured live delivery p95 at **67 ms** (max 478 ms), and measured connection p95 at **916 ms**. This was measured inside the local WSL Compose network, not from a public cloud link. A PostgreSQL custom-format archive was created under `backups/`, verified with `pg_restore --list`, and restored into a disposable PostgreSQL 16 container; all nine database tables were present after restore.

## Not run

- The k6 results are local checks, not public-network or production-capacity guarantees. A restore to a disposable local database passed; a production recovery drill remains untested.
- Frontend component/integration tests and public 50-client load/recovery tests: not configured or not executed. Basic public deployment checks are recorded below.

## Security and load-readiness follow-up

- Production FastAPI docs, ReDoc, and OpenAPI routes were confirmed disabled by importing the app with production settings. Nginx now sets `nosniff`, frame denial, and referrer-policy headers; applies 10 requests/minute with a burst of 5 to login/signup per client IP; and caps WebSocket connections at 60 per client IP.
- Updated `load-test.js` to check WebSocket upgrade, ready events, increasing ball sequences, and live-ball latency, with configurable URL/VU/duration. The backend application suite passed **62 tests**; targeted simulator tests after the live-event timestamp fix passed **20 tests**. The repository-wide pytest command also collects the standalone `test_db.py` connectivity script, which timed out against its configured external database during this verification; that is separate from the application suite.
- The rebuilt WSL Compose stack reported all five services healthy; `/` and `/api/health` responded, and the demo match was live. Specific rate-limit behavior has not been tested. The rate and connection limits are only effective when requests pass through Nginx.
- Added `scripts/backup-postgres.ps1` for Windows Docker CLI use and `scripts/backup-postgres-wsl.sh` for Ubuntu WSL. The WSL script created and verified a timestamped custom-format archive; restoring it to a disposable PostgreSQL 16 container recovered all nine tables.
- Deployment verification: production settings accepted valid PostgreSQL/JWT configuration; `docker compose config --quiet` passed; backend suite **62 passed**; frontend lint/build passed; Docker image rebuild passed; all five local containers became healthy. Vercel frontend and Render backend are live over HTTPS. Public health returned `{"status":"ok"}`, the match list returned the demo match, a CORS preflight from Vercel returned HTTP 200, and the secure WebSocket delivered increasing ball sequences. The Vite build still prints upstream `use client` directive warnings. Public 50-client load and production recovery remain unverified.
