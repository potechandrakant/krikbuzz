# Krikbuzz Live Audit Report

## Executive summary

The authentication, two-innings scorecard/result, match restart, live-delivery replay, and analytics paths have been reviewed and repaired where practical. An Alembic baseline now replaces implicit startup `create_all` and runs during container startup. A one-time production admin command is now available and covered by tests. The application is deployed to Vercel and Render with HTTPS, and public health, CORS, match API, and WebSocket smoke checks passed. Existing schema evolution, required AI moderation/per-delivery commentary, public load behavior, and multi-instance behavior remain incomplete or unverified.

This report describes the checked-out workspace as it exists now. The workspace has no Git metadata, so a baseline diff and repository history review were unavailable.

## Scope

Reviewed the FastAPI routes, settings, database models and tests; React authentication, match and analytics UI; Vite configuration; Docker Compose and Nginx configuration; and setup documentation. Checks covered auth and API contracts, result/restart behavior, ball replay, theme switching, WebSocket readiness, responsive chart behavior, and builds. This was a focused application audit, not an exhaustive third-party dependency or penetration assessment.

## Feature status checklist

| Area | Status | Evidence / remaining gap |
|---|---|---|
| Authentication | Partially implemented | Signup/login/JWT/protected routes, display-name updates, and a one-time production admin command exist; token revocation and secure cookie storage are absent. |
| Home and navigation | Partially implemented | Existing routes render; a profile page and mobile bottom navigation are connected; upcoming match scheduling, notifications, and several requested sections are not implemented. |
| Live match / scorecard | Partially implemented | Persisted demo scoreboard, two innings, scorecards and result exist; simulator is synthetic and not cricket-rule complete. |
| Analytics | Implemented for demo data | Run progression, runs-per-over, wicket markers and timeline are rendered; accuracy depends on the synthetic scorecard feed. |
| Ball WebSocket | Partially implemented | Persistence, sequence replay, heartbeat, Redis Pub/Sub fan-out and per-process deduplication exist; multi-instance delivery and failure behavior remain unverified. |
| Predictions | Partially implemented | Submit/lock/scoring, signed-in prediction history, status display, and match leaderboard exist; current-user rank and live scoring updates are absent. |
| Fan chat | Partially implemented | Authenticated send, history retrieval, persistence, deterministic filtering, and client WebSocket receive are connected; AI moderation and distributed rate-limit verification are absent. |
| Ask Match / AI commentary | Partially implemented | Gemini powers Ask Match and can supplement wicket/boundary commentary; other balls use factual fallback, AI moderation and AI commentary on every ball are missing. |
| Admin | Partially implemented | Server-side simulator controls and stats are protected; a lightweight dashboard and one-time production admin command exist; broader match-management UI is absent. |
| Database | Partially implemented | SQLAlchemy models and persistent SQLite/PostgreSQL configuration exist; Alembic baseline is added, but explicit legacy schema evolution and production PostgreSQL verification remain. |
| Deployment | Partially implemented | Vercel frontend and Render API/PostgreSQL/Key Value are deployed with HTTPS; public health, CORS, match API, and WebSocket smoke checks passed. Free-tier sleep and database expiry limit availability and retention. |
| QA | Partially implemented | 62 backend tests, React Hooks ESLint, TypeScript/production build, and Compose configuration pass; a corrected local 50-client run measured 757 live balls at 67 ms p95; public 50-client load testing and frontend component tests remain absent. |

## Findings

### High — Existing database has legacy innings outside the two-innings model

The supported schema restricts innings to 1 and 2, and match detail displays only those innings. Read-only inspection of the existing `backend/krikbuzz.db`, however, found six innings attached to the active `demo` match (innings 3–6 contained 460 deliveries). The current match had two scorecards and a completed result, but the old rows were still returned by ball replay. `create_all` does not migrate existing schemas or repair this legacy data.

**Mitigation made:** replay now exposes only innings 1 and 2. The first Alembic baseline preserves a complete existing schema and its rows, creates a fresh schema on an empty database, and refuses to run against a partial schema. It does not delete, rewrite, or reconcile legacy rows.

**Remaining:** back up and review existing databases, add explicit forward migrations for existing schema drift, and decide how to archive or reconcile old invalid rows before production rollout. See [`backend/app/models.py`](./backend/app/models.py), [`backend/app/main.py`](./backend/app/main.py), and [`backend/tests/test_api.py`](./backend/tests/test_api.py).

### High — Realtime and simulator state only work reliably in one backend process

WebSocket connections and per-match send locks are held in each worker's memory. Redis Pub/Sub relays delivery events across workers, and a Redis lease coordinates simulator ownership. The multi-instance path has not been validated under load or Redis/worker failures, so use one backend process until those checks pass.

**Remaining:** run two backend processes with Redis and verify event ordering, delivery latency, reconnect replay, simulator ownership, and behavior during Redis/worker failures. Until that passes, deploy one backend process. See [`backend/app/main.py`](./backend/app/main.py) and [`docker-compose.yml`](./docker-compose.yml).

### Medium — The demo simulator is not a complete cricket scoring engine

The simulator chooses outcomes randomly, uses fixed batter/bowler identifiers, and does not model normal strike rotation or full dismissal/scoring rules. The resulting scorecards, predictions, and match result are useful for a demo but should not be presented as authoritative match data. This audit verifies the implemented two-innings limit and result calculation, not cricket-rule completeness.

### Medium — Production account and abuse controls are incomplete

Production correctly rejects development-admin seeding. A separate interactive production admin-provisioning command now exists and is unit-tested, but has not yet been exercised against a running Compose database. JWTs are stored in browser local storage and expire after seven days; client logout does not revoke a token already issued. Nginx now limits login/signup requests and WebSocket connections per client IP; these edge limits do not apply when clients bypass Nginx and reach the API directly.

**Remaining:** execute and document the admin bootstrap/rotation procedure against the deployment, keep the API behind the configured edge limits, and review token lifetime/revocation requirements. See [`backend/app/bootstrap_admin.py`](./backend/app/bootstrap_admin.py), [`backend/app/core/security.py`](./backend/app/core/security.py), and [`frontend/src/main.tsx`](./frontend/src/main.tsx).

### Medium — Gemini coverage is incomplete

With a key configured, Ask Match calls Gemini and ball commentary requests an allowed reaction for wickets and boundaries. All other deliveries use factual fallback commentary; chat moderation uses deterministic local rules. Redis-backed Pub/Sub, simulator ownership, and AI quota tracking are implemented, with single-process fallback when Redis is unavailable. Multi-replica delivery still needs load and failure testing. The UI and API should not be described as providing AI chat moderation or AI commentary for every ball.

### Medium — Frontend automated checks are limited

The frontend now has a React Hooks ESLint check and TypeScript/production build, but no component/browser test suite. Authentication persistence and theme toggling were checked manually in the browser; those flows are not yet protected by automated UI tests.

### Low — Production build emits dependency directive warnings

`npm run build` succeeds, but Vite/Rolldown reports `[MODULE_LEVEL_DIRECTIVE]` warnings for upstream `"use client"` directives in React Query, React Router, and Lucide modules. The analytics chunk is 458.03 kB raw (127.43 kB gzip). These warnings did not fail the build; investigate them when updating the bundler/dependencies or optimizing the chart bundle.

## Repairs and behavior verified

- Authentication API signup/login returns a usable token; duplicate signup is rejected. The frontend validates stored user data and clears the local session on HTTP 401.
- Production settings reject weak/placeholder JWT secrets, SQLite, placeholder PostgreSQL passwords, and development-admin seeding. CORS no longer allows credentialed wildcard origins.
- Match detail exposes no more than two scorecards and calculates a result after the second innings. Restart archives previous deliveries and starts a fresh first innings.
- Ball replay now includes per-delivery cumulative totals and innings, supports `since` replay, and excludes legacy innings beyond 2. Replay/live delivery serialization and frontend sequence deduplication reduce the replay-to-live race for a single process.
- The full scorecard includes batting/bowling figures, extras, fall of wickets, partnerships, and over totals.
- Analytics show cumulative runs, runs per over, exact over.ball wicket events, and team-colored wicket labels above the corresponding team bars. The runs-per-over chart scrolls horizontally on narrow screens rather than overflowing the page.
- The Vite development proxy and Docker build-time API configuration are aligned; Nginx routes API documentation to FastAPI. The development `.env.example` no longer supplies a known placeholder admin account.
- Authenticated chat history now loads from the API; the chat page receives and deduplicates live messages over the match WebSocket.
- A centralized Axios client now sets the environment-based API origin, request timeout, bearer token, 401 cleanup, and WebSocket endpoint.
- Prediction history now has an authenticated API and the frontend displays pending/scored state and disables a submitted over.
- Authenticated profile retrieval and display-name updates are connected to the profile page; the server retains authority over email and role.
- Mobile users have persistent Home, Matches, Predict, Chat, and Profile navigation.

## Verification results

| Check | Result |
|---|---|
| `python -m pytest -q --basetemp=.pytest-tmp` | **20 passed** |
| `python -m compileall -q app migrations` | Passed |
| Alembic baseline on a copied legacy SQLite database | Passed; row counts unchanged across all 8 application tables |
| Alembic fresh/complete/partial schema tests | Passed; new schema created, complete records retained, partial schema refused |
| `python -m alembic heads` | One head: `45007ed44a6d` |
| Alembic baseline on local `backend/krikbuzz.db` | Applied; all eight application-table row counts unchanged |
| `npm run lint` | Passed (React Hooks rules) |
| `npm run build` | Passed (`tsc` + Vite build); upstream directive warnings noted above |
| Centralized API client | Build-verified; timeout, base URL, bearer headers and 401 session clearing centralized |
| `npm audit --omit=dev --audit-level=high` | Passed; 0 production dependency vulnerabilities reported |
| Backend `/api/health`, development `/docs`, match detail and ball replay | HTTP 200 |
| Docker Compose local stack | PostgreSQL, Redis, backend, frontend and Nginx all healthy; site returned HTTP 200 and `/api/health` returned `{"status":"ok"}` |
| 20-VU, 30-second k6 WebSocket baseline | Passed; 4,780/4,780 checks, WebSocket connection p95 136 ms |
| 50-VU, 30-second k6 WebSocket run | Corrected run passed 2,057/2,057 checks; 757 live-ball samples, delivery p95 67 ms/max 478 ms, connection p95 916 ms; measured inside local WSL Compose, not on a public link |
| PostgreSQL backup and disposable restore | Archive verified; restore recovered all nine tables in a disposable PostgreSQL 16 container |
| Vite `/api/health` proxy | HTTP 200 |
| Existing demo match | Exactly 2 scorecards, result present; replay returns 286 deliveries from innings 1 and 2 |
| Browser WebSocket via Vite proxy | Received `ready` |
| Browser theme toggle | Changed theme and restored original preference |
| Browser analytics | Rendered; mobile chart overflow was checked earlier in the audit |
| Persistent SQLite test safety | Tests use in-memory SQLite; observed `backend/krikbuzz.db` modification time unchanged during the test run |

The test suite covers API/auth contracts, CORS, replay, prediction validation/scoring, result calculation, restart archival, chat behavior, and production settings. It does not provide broad integration coverage for every admin action or every cricket scoring rule.

## Not verified / release blockers

- Specific Nginx rate-limit and WebSocket cap behavior under rejected/excess traffic.
- Forward Alembic upgrades for existing schema changes, migration backups, and production data repair.
- Multi-process/multi-replica realtime behavior and public-network latency.
- Interactive production admin command against Compose, operational secrets rotation, dependency vulnerability scanning, and full end-to-end browser tests.

## Recommended next steps

1. Add explicit Alembic revisions for future schema changes and test upgrades against restored production copies; explicitly reconcile innings 3+ without deleting history.
2. Validate Redis-backed event fan-out and single simulator ownership in Compose before scaling backend replicas.
3. Run the interactive production admin command against Compose and document a secure rotation/account-recovery process.
4. Keep login/signup and WebSocket traffic behind Nginx limits; add chat rate limits and automated frontend auth/theme tests.
5. Increase the passing 20-client k6 baseline in staging and define delivery-latency and error-rate thresholds; test rate-limit behavior and production recovery procedures.
6. Replace the random demo generator with a rules-tested scoring engine before treating its scorecards or predictions as real match data.
