# Architecture

## Runtime flow

```text
                        +------------------+
Browser (React/Vite) -->| Nginx / TLS edge  |---> Static frontend
   HTTP /api, WS /ws    +--------+---------+
                                 |
                                 v
                         FastAPI application <---- Gemini API
                          /             \
            SQLAlchemy  /               \ Redis Pub/Sub + simulator lease
                       v                 v
                PostgreSQL          Redis (Compose)
```

The frontend is a compact React application in `frontend/src/App.tsx`; it uses TanStack Query for periodic match refreshes and a native WebSocket for live ball events. The shared Axios client in `frontend/src/api.ts` centralizes the API base URL, request timeout, bearer header, expired-session handling, and WebSocket URL construction.

FastAPI routes and simulator logic currently live in `backend/app/main.py`. SQLAlchemy entities are in `backend/app/models.py`; settings and database sessions are in `backend/app/core`. New databases are created by Alembic revisions in `backend/migrations`. The baseline does not alter a complete legacy schema and refuses a partial schema to avoid implicit or destructive repair.

## Persistence and realtime

PostgreSQL is the Compose database. SQLite is the default for local development and test fixtures use isolated in-memory databases. Ball events are persisted before broadcast and are replayed from the database in sequence order. The demo match uses a single backend simulator loop.

Redis Pub/Sub carries delivery events between backend processes, and a Redis lease coordinates simulator ownership. Each backend process still maintains its own local WebSocket connection registry, so multi-instance delivery and failure behavior need an explicit load test before scaling. When configured, Gemini supports Ask Match and supplementary wicket/boundary reactions; per-delivery AI commentary and AI chat moderation are not implemented.

## Main entities

- `User`: identity, password hash, role, and timestamps.
- `Match`: teams, venue, format, status, and current innings.
- `Innings`: at most two innings per match in the current model.
- `Ball`: persisted delivery, sequence, scoring, batter/bowler references, and commentary.
- `Prediction`: one user prediction per match innings and over.
- `ChatMessage`: persisted approved fan message.
- `Commentary`: optional generated text associated with a ball.
- `Player`: player identity/team/role used by scorecards.

## Boundaries and limitations

There is not yet a distinct service/repository layer; route handlers directly access SQLAlchemy. Match scheduling, global user profiles, upcoming matches, and notifications are not implemented. A one-time interactive production admin bootstrap is available. The simulator is synthetic demo behavior, not an authoritative scoring product.
