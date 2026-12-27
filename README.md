# Krikbuzz Live

Krikbuzz Live is a full-stack, real-time cricket match centre for live scores, predictions, fan chat, leaderboards, and grounded match questions.

See [AUDIT_REPORT.md](./AUDIT_REPORT.md) for verified behavior, remaining risks, and deployment gaps.
See [ARCHITECTURE.md](./ARCHITECTURE.md), [API_DOCUMENTATION.md](./API_DOCUMENTATION.md),
[DEPLOYMENT.md](./DEPLOYMENT.md), and [TEST_REPORT.md](./TEST_REPORT.md) for implementation and
operations details.

## Stack

- Frontend: React, Vite, TypeScript, TanStack Query, Lucide, Recharts
- Backend: Python 3.12+, FastAPI, SQLAlchemy 2, Pydantic, JWT
- Data: PostgreSQL (Compose), SQLite (development); Redis-backed WebSocket fan-out, simulator ownership, and shared AI quota tracking
- Realtime: native WebSockets at `/ws`
- Deployment: Docker Compose, Nginx

## Local development

Requirements: Python 3.12+ and Node.js 22+ for local development. The Compose stack needs Docker Desktop or Docker Engine with the Compose plugin (including Docker Engine inside WSL 2).

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Vite listens on network interfaces and proxies `/api` and `/ws` to `127.0.0.1:8000`, so LAN browsers use the same host as the frontend. The centralized frontend API client uses same-origin requests by default; set `VITE_API_BASE_URL` only when the API is served from a separate origin. The backend uses SQLite by default for local development and PostgreSQL through `DATABASE_URL` in Compose.
To enable the development-only admin seed and completed-match Restart button, set `DEV_ADMIN_EMAIL` and `DEV_ADMIN_PASSWORD` in the root `.env` before starting the backend. The configured account is assigned the admin role at startup. In production, run `docker compose exec backend python -m app.bootstrap_admin admin@example.com` after the backend is healthy; it prompts for the password without echoing it.

The full scorecard includes batting dismissals and strike rates, bowling figures, extras breakdown, fall of wickets, partnerships, and over-by-over totals. Restarting archives the completed match data rather than deleting its deliveries.

## Environment

Copy `.env.example` to `.env` at the project root. Before running Compose, replace the PostgreSQL password and JWT secret placeholders with random values; Compose uses PostgreSQL and production settings reject placeholder secrets, SQLite, and development-admin seeding. `VITE_API_BASE_URL` is optional; the default is same-origin. `GEMINI_API_KEY` enables Ask Match and supplementary commentary on wickets and boundaries. Chat moderation is deterministic, and AI commentary for every delivery is not implemented yet. Production admin provisioning also needs a separate secure setup. Never put API keys in frontend environment variables.

```env
POSTGRES_PASSWORD=replace-with-a-random-url-safe-password
JWT_SECRET=replace-with-at-least-32-random-characters
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3.8-flash
VITE_API_BASE_URL=
```

## Docker

```bash
cd /mnt/d/Accio_job/krikbuzz_live
docker compose up --build -d
docker compose ps
```

Run those commands from Ubuntu WSL when using the WSL Docker Engine. Open `http://localhost/` for the frontend; the reverse proxy listens on ports 80 and 8000. API documentation is disabled in the production Compose configuration and remains available only in local development.

## Feature status and AI usage

- Implemented: auth and server-side roles, persistent demo scores and replay, predictions/scoring, leaderboards, realtime chat, an admin simulator control page, grounded Ask Match fallback, Compose deployment, and database backups.
- Partial: complete cricket scoring rules, live leaderboard updates, Gemini commentary for every delivery, AI chat moderation, and public 50-client load verification. The app is deployed on Vercel and Render with public API, CORS, and WebSocket smoke checks passed. A local 50-client/30-second run measured live-delivery p95 at 67 ms; public load latency remains unverified.
- AI use: when `GEMINI_API_KEY` is configured, Ask Match receives a prompt containing stored match context and is instructed to use only those facts; a deterministic data-grounded answer is returned if Gemini is unavailable. Gemini commentary is requested only for wickets and boundaries and is restricted to approved reaction phrases. Chat moderation is deterministic and does not call an LLM.
- Test logins: no shared public credentials are provided. Create a fan account through signup; create the deployment admin with the one-time command above.

## API

- `GET /api/health`
- `POST /api/auth/signup`
- `POST /api/auth/login`
- `GET /api/auth/me`
- `PATCH /api/auth/me` (display name only)
- `GET /api/matches`
- `GET /api/matches/{id}`
- `GET /api/matches/{id}/balls?since=0`
- `GET /api/matches/{id}/predictions/mine`
- `POST /api/matches/{id}/predictions`
- `GET /api/matches/{id}/leaderboard`
- `POST /api/matches/{id}/chat`
- `GET /api/matches/{id}/chat?limit=50`
- `POST /api/matches/{id}/ask`
- `POST /api/matches/{id}/simulate?action=start|stop`
- `POST /api/matches/{id}/restart` (admin only; archives the completed demo and starts a fresh match)
- `GET /api/admin/stats`

All protected endpoints require `Authorization: Bearer <token>`.

Example signup:

```bash
curl -X POST http://localhost:8000/api/auth/signup ^
  -H "Content-Type: application/json" ^
  -d "{\"email\":\"fan@example.com\",\"password\":\"SecurePassword123\",\"name\":\"Cricket Fan\"}"
```

## WebSocket

Connect to:

```text
ws://localhost:8000/ws?matchId=demo&since=0
```

The server replays persisted events with `seq > since`, then broadcasts live ball events. The frontend tracks the latest sequence and reconnects automatically.

## Demo simulator

Match `demo` starts automatically and emits a scored delivery at least every three seconds. The backend simulator is independent of browser connections and persists all deliveries.

## Tests

```bash
cd backend
pytest -q
```

The API tests use an in-memory SQLite database and do not drop or modify `backend/krikbuzz.db`.
Apply pending schema changes before starting the backend with `python -m alembic upgrade head`.
The initial migration creates a fresh schema or safely records the baseline for a complete existing
schema without dropping or rewriting application rows. It intentionally refuses partial schemas
until an explicit, data-preserving migration is available.

Frontend build:

```bash
cd frontend
npm run lint
npm run build
```

## WebSocket load test

```bash
k6 run load-test.js
```

The script defaults to 50 concurrent WebSocket clients for 30 seconds. It reads the latest sequence before connecting so the test measures newly generated live deliveries, and checks the upgrade, ready event, increasing sequences, and live-ball latency. Override the target and load with `KRIKBUZZ_WS_URL`, `KRIKBUZZ_VUS`, and `KRIKBUZZ_DURATION`. It does not claim 100,000-fan support. At that scale, use horizontally scaled WebSocket instances, Redis fan-out, a load balancer with sticky or shared session support, bounded queues/backpressure, connection limits, and database replay/write partitioning.

## Security

- Passwords are bcrypt-hashed.
- JWT role authorization is verified by the database user record.
- CORS origins are configurable; credentialed wildcard CORS is disabled.
- Production settings reject the development JWT secret, placeholder database passwords, SQLite, and development-admin seeding.
- Production disables the FastAPI docs, OpenAPI schema, and ReDoc routes. Nginx adds browser security headers, limits login/signup requests, and caps WebSocket connections at 60 per client IP.
- User text is HTML-escaped; a small deterministic phrase filter returns HTTP 422 for selected abusive phrases.
- Secrets belong only in server environment variables.
- Development SQLite is not suitable for production.

## Known limitations

When configured, Gemini powers Ask Match and supplements commentary for wickets and boundaries. Other balls use factual fallback commentary, and chat moderation uses deterministic local rules. Redis backs WebSocket fan-out, simulator ownership, and shared AI quota tracking; the app falls back to local broadcasting if Redis is unavailable. Multi-instance behavior still needs load and failure testing. Alembic provides a non-destructive initial baseline, but does not yet migrate legacy schema drift. Production admin provisioning, off-host backups, public load testing, and the free-tier availability limits still need attention. The frontend has a React Hooks lint check but no dedicated component-test suite.
