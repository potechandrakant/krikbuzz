# API documentation

Interactive OpenAPI documentation is served at `/docs` when the backend is running. The current application API is summarized below. Protected HTTP routes require `Authorization: Bearer <token>`.

## Health and matches

### `GET /api/health`

Executes a database query and returns `{"status":"ok"}` when the database is reachable.

### `GET /api/matches`

Returns match summaries with `id`, `title`, `teamA`, `teamB`, `venue`, `matchFormat`, and `status`.

### `GET /api/matches/{match_id}`

Returns match metadata, current innings/score, result when completed, up to two innings scorecards, batting and bowling figures, extras, partnerships, fall of wickets, over totals, and recent deliveries. Returns `404` when the match or current innings does not exist.

### `GET /api/matches/{match_id}/balls?since=0`

Returns persisted ball events with `seq`, innings, over/ball, runs, cumulative innings runs and wickets, extras, wicket/legal-ball flags, commentary, and timestamp. `since` is a non-negative sequence watermark; events are ordered and have `seq > since`. Unknown matches return `404`. Legacy innings greater than two are excluded.

## Authentication

### `POST /api/auth/signup`

Request:

```json
{"email":"fan@example.com","password":"SecurePassword123","name":"Cricket Fan"}
```

`name` is optional at the API level. Passwords must contain at least 8 characters and at most 72 UTF-8 bytes. Returns a bearer token and user summary. Duplicate email returns `409`; validation errors return `422`.

### `POST /api/auth/login`

Request:

```json
{"email":"fan@example.com","password":"SecurePassword123"}
```

Returns a bearer token and user summary; invalid credentials return `401`. Tokens currently expire after seven days.

### `GET /api/auth/me`

Authenticated request returning the signed-in user's `id`, `name`, `email`, and server-authoritative `role`.

### `PATCH /api/auth/me`

Authenticated request to update the display name:

```json
{"name":"Cricket Fan"}
```

Names are trimmed and must contain 1–80 characters. Email and role are not editable through this endpoint.

## Predictions and leaderboard

### `GET /api/matches/{match_id}/predictions/mine`

Authenticated request for the signed-in user's predictions for this match, ordered by innings and over. Each row contains `innings`, `over`, `bucket`, `points`, and `status` (`pending` or `scored`). Unknown matches return `404`.

### `POST /api/matches/{match_id}/predictions`

Authenticated request:

```json
{"innings":1,"over":2,"bucket":"6-10"}
```

Valid buckets are `0-5`, `6-10`, and `11+`. One prediction per user, match, innings, and over is enforced by a database unique constraint. Only the next over of the live innings accepts submissions. Repeated or locked submissions return `409`; invalid input returns `422`. Exact bucket scores 10, adjacent bucket scores 3, otherwise 0. The UI reads the signed-in user's history to show pending/scored submissions.

### `GET /api/matches/{match_id}/leaderboard`

Returns rows with `rank`, `name`, `points`, `correct`, `total`, and `accuracy`. This is a per-match leaderboard; global rankings and personal prediction history are not currently implemented.

## Fan chat and Ask Match

### `GET /api/matches/{match_id}/chat?limit=50`

Authenticated request for the latest messages (1–100). Returns an oldest-to-newest array containing `id`, `user`, `text`, and `createdAt`. Unknown matches return `404`.

### `POST /api/matches/{match_id}/chat`

Authenticated request: `{"text":"Great shot!"}`. Messages are HTML-escaped, persisted, and broadcast to connected WebSocket clients. Local deterministic moderation blocks explicit threats and targeted insults, plus high-confidence spam signals such as repeated characters or words, long all-caps messages, and three or more URLs. Blocked messages return a generic `422`; the API does not expose the internal moderation category. Duplicate messages from the same user in the same match within five seconds and more than five messages in ten seconds return `429`. Moderation does not call Gemini or another external service.

### `POST /api/matches/{match_id}/ask`

Authenticated request: `{"question":"What is the current score?"}`. Returns `{"answer":"..."}`. The implementation supports simple score, wickets, and run-rate questions from current database state and gives an explicit unavailable answer otherwise. It does not call Gemini; current-bowler and top-scorer answers are not fully data-grounded.

## Admin operations

All routes in this section require an account whose server-side role is `admin`. Public signup always creates a `fan`; clients cannot set or change their role. Admin accounts are provisioned through the configured development-admin seed or controlled database operations.

### `GET /api/admin/stats`

Returns registered user count, WebSocket connections on the responding worker, and the simulator running state. When Redis is available, simulator state is read from Redis so the dashboard reflects the shared state.

### `POST /api/matches/{match_id}/simulate?action=start|stop`

Admin-only control of the demo simulator. Starting a completed match returns `409`; a non-demo match returns `400`.

### `POST /api/matches/{match_id}/restart`

Admin-only restart of a completed demo match. The completed match data is archived, and a new first innings starts. Non-demo matches return `400`; a match that is not complete returns `409`.

### `GET /api/admin/stats`

Admin-only current user count, WebSocket connection count on the responding worker, and simulator state. When Redis is available, the simulator state is read from Redis. The connection count is local to one worker.

## WebSocket

Connect to `/ws?matchId=demo&since=0`. The server replays stored ball events after the sequence watermark, then sends `{"type":"ready",...}` and live `ball`, `chat`, and heartbeat `ping` events. The frontend reconnects with its latest processed ball sequence. Redis Pub/Sub fans events out across workers; each worker tracks its own WebSocket connections.

For the exact generated request and response schemas, use `/openapi.json` or `/docs`.
