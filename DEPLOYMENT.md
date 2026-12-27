# Deployment

## Current deployment shape

Docker Compose runs PostgreSQL, Redis, the FastAPI backend, a static Vite build, and the public Nginx reverse proxy. The backend container runs `alembic upgrade head` before starting Uvicorn. PostgreSQL, Redis, backend, frontend, and proxy have health checks; Nginx waits for the backend and frontend health checks before starting.

The reverse proxy serves the site and API on ports 80 and 8000. FastAPI docs are available only outside production. Both ports are plain HTTP. For a public deployment, put a TLS-terminating load balancer or HTTPS reverse proxy in front, redirect HTTP to HTTPS, and configure its WebSocket forwarding and idle timeout. Do not expose the PostgreSQL or Redis container ports publicly.

## Vercel frontend with a Render backend

The root `render.yaml` defines the FastAPI backend, PostgreSQL database, and Redis-compatible Key Value service. In Render, create a Blueprint from the `potechandrakant/krikbuzz` GitHub repository and apply the Blueprint. `CORS_ORIGINS` is set to the Vercel production origin. Update it if the Vercel domain changes. The backend Dockerfile uses Render's assigned `PORT` and runs Alembic before starting FastAPI.

The Vercel project is deployed at `https://krikbuzz-live-iota-eight.vercel.app`. It imports the same GitHub repository with root directory `frontend`, build command `npm run build`, and output directory `dist`. The included `frontend/vercel.json` enables React Router deep links.

The deployed frontend uses this Vercel production environment value:

- `VITE_API_BASE_URL`: the public HTTPS origin for the backend, such as `https://api.example.com` (no trailing slash).

Set this backend environment value to the exact Vercel production origin:

- `CORS_ORIGINS`: for example, `https://krikbuzz-live.vercel.app`.

Render provides HTTPS for the backend service and forwards WebSocket traffic. Its `CORS_ORIGINS` is set to the exact Vercel production origin. Keep PostgreSQL, Redis, `POSTGRES_PASSWORD`, and `JWT_SECRET` on the backend host only.

### Public deployment verification

- Frontend: `https://krikbuzz-live-iota-eight.vercel.app` serves the Krikbuzz Live page.
- Backend: `https://krikbuzz-api-ky68.onrender.com/api/health` returns `{"status":"ok"}`.
- Match API: the public `/api/matches` endpoint returns the live demo match.
- CORS: an `OPTIONS` preflight from the Vercel origin returns HTTP 200 and the expected `access-control-allow-origin` header.
- Secure WebSocket: `wss://krikbuzz-api-ky68.onrender.com/ws?matchId=demo&since=0` delivered increasing ball sequence numbers during a live smoke check.
- A public 50-client load test has not been run. The recorded 50-client result is from the local WSL Docker network only.

### Free-tier limits

The Render Blueprint uses free plans because this project needs a no-cost competition deployment. Render's free web service can sleep after 15 minutes without incoming traffic, and its free PostgreSQL database expires 30 days after creation. Free Key Value is in-memory and can lose state after a restart. This is suitable for a temporary demo but does not guarantee an always-live simulator or data retention through January 31. Upgrade the affected services or switch to persistent paid hosting before relying on it for the brief's full availability window.

## Prepare secrets

1. Copy `.env.example` to `.env` in the project root.
2. Set `POSTGRES_PASSWORD` to a random URL-safe value of at least 16 bytes.
3. Set `JWT_SECRET` to an independent random value of at least 32 bytes.
4. Keep `DEV_ADMIN_EMAIL` and `DEV_ADMIN_PASSWORD` blank in production. Production settings reject either value. After the backend is healthy, provision an admin with the one-time interactive command below.
5. Leave `VITE_API_BASE_URL` blank when Nginx serves both the app and `/api` on the same origin. It is a frontend build-time setting, not a runtime container setting.
6. Set `GEMINI_API_KEY` if you want Ask Match and supplementary Gemini reactions on wickets and boundaries. Keep the key in the backend environment; it is not a `VITE_*` setting.

Avoid special characters that require URL encoding in `POSTGRES_PASSWORD` when using the current Compose `DATABASE_URL` interpolation. Never commit `.env` or put server credentials in a `VITE_*` variable.

## Provision the production admin

Production signup creates fan accounts only. After the stack is healthy, run this from the project directory in Ubuntu WSL. It prompts for the email and a 12-character-minimum password without echoing the password. It creates a new administrator or promotes the matching existing account and sets the password you enter.

```bash
docker compose exec backend python -m app.bootstrap_admin admin@example.com
```

The command refuses to run unless `APP_ENV=production`. Store the credentials in your password manager. Repeat only when intentionally rotating the admin password.

## Remaining deployment blockers

- Chat moderation is deterministic phrase/spam filtering, not AI moderation. Gemini commentary is supplementary and only requested for wickets and boundaries, not every delivery.
- Local Compose exposes plain HTTP on ports 80 and 8000; the public Render and Vercel services use HTTPS.
- The local WSL Compose stack was rebuilt and all five services became healthy. Basic public API, CORS, and WebSocket smoke checks passed; public load and recovery checks remain unverified.

## Start the stack

Docker Engine and the Compose plugin are installed in Ubuntu 22.04 on WSL 2. Open Ubuntu, then run from the repository:

```bash
cd /mnt/d/Accio_job/krikbuzz_live
docker compose config
docker compose up --build -d
docker compose ps
```

Open `http://localhost/` for the site. API docs are disabled in the production Compose configuration. Check `docker compose logs --tail 100 backend` if the backend does not become healthy. A migration failure intentionally prevents Uvicorn from starting. From PowerShell, the same commands can be run through `wsl -d Ubuntu-22.04 -- bash -lc 'cd /mnt/d/Accio_job/krikbuzz_live && docker compose up --build -d'`.

## Database migrations and existing data

The baseline migration creates tables on a new database. For a complete existing Krikbuzz schema, it records the baseline without deleting or rewriting application rows. It refuses a partial schema. This baseline does not reconcile schema drift or legacy innings outside the two-innings match model.

Before applying migrations to important data:

1. Take and verify a database backup.
2. Test the upgrade against a restored copy.
3. Review each migration and confirm its data-preservation behavior.
4. Run `python -m alembic upgrade head` from `backend` (Compose runs this at backend startup).

The initial baseline is deliberately non-reversible because dropping its tables would destroy user and match history. Roll back an application release using a tested forward migration or database restore procedure, never an automatic destructive downgrade.

## PostgreSQL backups

With the Compose stack healthy, create and verify a compressed PostgreSQL archive from Ubuntu WSL with:

```bash
bash scripts/backup-postgres-wsl.sh
```

On a Windows PowerShell setup connected to Docker Desktop, use:

```powershell
.\scripts\backup-postgres.ps1
```

The script writes a timestamped archive under `backups/`, verifies that PostgreSQL can list its contents, and removes only its temporary copy inside the database container. Keep the resulting archive on a separate protected drive or backup service; the local `backups/` directory is ignored by Git. Test restores against a disposable database before using an archive for recovery.

## Scaling and security limitations

Redis Pub/Sub carries ball events between backend processes, and a Redis lease coordinates simulator ownership. Each backend process still keeps its own WebSocket connection registry and local send locks. Keep one backend process for the current deployment until multi-instance behavior is verified under load; the presence of Redis alone is not evidence of a tested multi-instance guarantee.

Compose health checks cover PostgreSQL, Redis, backend, frontend, and Nginx. Container JSON logs are bounded to three 10 MB files per service; inspect them with `docker compose logs --tail 100`. This deployment has not been validated against a public cloud, TLS termination, or a managed PostgreSQL server. Run the production admin command, add external monitoring and off-host backups, and plan secret rotation before public launch. Nginx currently limits login/signup to 10 requests per minute per IP with a burst of 5, and WebSocket connections to 60 per IP; tune these values for the deployment.
