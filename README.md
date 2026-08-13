# E-Library Management System

A FastAPI-based digital library backend with JWT auth, AI-generated book summaries, borrowing/reservations, fines, analytics, and an optional Node.js live-transcription microservice.

---

## 1. Setup Instructions

### 1.1 Local run with SQLite (recommended for development)

```bash
cd E-Library
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env      # then fill in a real JWT_SECRET / OPENAI_API_KEY / SMTP_* if you need them
# .env defaults to sqlite:///./library.db; library.db is already seeded.
# To start from a fresh DB (creates tables + the FTS5 search index) instead:
python scripts/init_db.py
python scripts/seed_admin.py     # creates SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD

uvicorn app.main:app --reload --port 8000
```
Docs: `http://localhost:8000/docs` · Health check: `http://localhost:8000/health`

`requirements.txt` now installs cleanly on its own — `requests` and `email-validator` were missing before and have been added (see §5.1).

### 1.2 Docker Compose (Postgres + Redis)

```bash
cd E-Library
cp .env.example .env      # set real OPENAI_API_KEY / SMTP_* — do not reuse the sqlite defaults
docker compose up --build
```
Book search (`GET /api/books?q=...`) now works here too: the app detects it's running against Postgres and automatically uses a case-insensitive `ILIKE` search instead of SQLite's FTS5 syntax (see §5.2). It's less capable than FTS5 (no ranking/stemming), but it no longer breaks.

### 1.3 Optional — live transcription microservice
Still a separate Node process, not started by `docker-compose.yml`:
```bash
cd deepgram-service
npm install
cp .env.example .env      # set your real DEEPGRAM_API_KEY
node index.js             # listens on http://localhost:3001
```
`app/api/v1/transcribe.py` calls `http://localhost:3001/...` from the FastAPI process, so this must run on the same host. Note the behavior change in §5.3 — the service no longer starts transcribing automatically on boot; it waits for `POST /start-transcription`.

### 1.4 Environment variables (`.env`)
Copy `.env.example` → `.env` (and `deepgram-service/.env.example` → `deepgram-service/.env`) and fill in real values. Neither `.env` is committed with real secrets anymore — see §5.4.

| Variable | Used for |
|---|---|
| `DATABASE_URL` | SQLAlchemy connection string (sqlite locally, Postgres under Docker) |
| `REDIS_URL` | Cache backend; app falls back to an in-memory dict if Redis is unreachable |
| `JWT_SECRET` | Signs access/refresh tokens |
| `OPENAI_API_KEY` | Powers AI book summaries |
| `SEED_ADMIN_EMAIL` / `SEED_ADMIN_PASSWORD` | Used by `scripts/seed_admin.py` |
| `SMTP_*` | Password-reset / overdue / suspension emails |
| `DEBUG` | *(new)* `true` includes raw exception text in 500 responses — local debugging only |
| `ALLOWED_ORIGINS` | *(new)* comma-separated CORS allow-list, or `*` for all (dev default) |

---

## 2. Approach / Architecture

Layered FastAPI app, following clean-architecture ideas for the borrow/return flow and a simpler service-layer pattern everywhere else:

```
app/
├── api/v1/               # HTTP routers — request parsing, auth deps, response shaping
├── application/          # Use cases (borrow/return) — orchestration, no I/O details
├── domain/repositories/  # Abstract repository interfaces (ABCs)
├── infrastructure/       # Concrete SQLAlchemy repository implementations
├── services/             # Cross-cutting concerns: auth, AI, email, cache, events, notifications
├── middleware/            # Rate limiting, idempotency, auth (JWT bearer), error handling
├── models/                # SQLAlchemy ORM models
├── schemas/               # Pydantic request/response models
└── core/                  # Config, DB engine/session (+ IS_SQLITE flag), security, event bus
```

**Request flow:** two global middlewares (rate limiting, then idempotency) wrap every request; each resource has its own router; a catch-all exception handler normalizes error responses. Auth is a `HTTPBearer` dependency (`get_current_user`) decoding a JWT; `require_roles([...])` wraps it for RBAC.

**Borrow/return** is implemented with explicit use cases + repository interfaces (`BorrowBookUseCase`, `ReturnBookUseCase`), so loan limits, suspension checks, atomic copy decrement, fine calculation, and reservation fulfillment are testable independently of FastAPI/SQLAlchemy. `BorrowBookUseCase` now checks the book exists and isn't soft-deleted *before* touching inventory (§5.1). Every other resource talks to SQLAlchemy directly from its router.

**Concurrency safety:** available-copy counts are changed with a single `UPDATE ... WHERE available_copies > 0` statement (checked via `rowcount`) rather than read-then-write, avoiding a race when two users try to borrow the last copy at once.

**Caching:** `services/cache_service.py` tries Redis on import and falls back to an in-process dict if it's unreachable — the app runs fine without Redis (used for book list/detail caching and the idempotency-key store).

**Idempotency:** mutating requests carrying an `Idempotency-Key` header have their response cached for one hour and replayed on retry.

**Events:** an in-memory `EventBus` (pub/sub, explicitly a stand-in for Kafka/RabbitMQ/Redis Pub-Sub) drives internal side effects; a separate `log_event()` call writes a persistent audit trail to the `events` table (used by `/api/admin/events`).

**Search:** `GET /api/books?q=` branches on the DB backend (`app.core.database.IS_SQLITE`) — SQLite uses the FTS5 virtual table (`books_fts`) with `bm25` ranking; any other DB (e.g. Postgres under Docker) uses a portable `ILIKE` substring match across title/author/description. Without `q`, it always uses the portable filter/sort/paginate path.

**Background jobs:** an APScheduler `BackgroundScheduler` runs `check_overdue_loans()` hourly.

**AI integration:** `services/ai_service.py` wraps the OpenAI SDK; failures degrade gracefully to `None` rather than breaking book creation, and AI summary requests are rate-limited per user (5/hour) separately from the global HTTP rate limiter.

---

## 3. Assumptions

- **Single-process deployment for in-memory state.** The AI rate limiter, HTTP rate limiter, `EventBus`, and Redis-fallback cache all live in process memory — fine for one `uvicorn` worker, not shared across multiple workers/replicas.
- **Soft delete is the norm for `Book`/`User`**, not for `Loan`/`Reservation`/`Review`. `DELETE /books/{id}/permanent` refuses to hard-delete a book that still has loan/reservation/review history (§5.1) rather than risk an `IntegrityError` or orphaned rows.
- **One review per user per book**, enforced via a DB unique constraint; re-reviewing upserts the existing row.
- **Fines are a flat rate per day late** (`FINE_PER_DAY = 0.5`), applied only at return time, with auto-suspension once a member's cumulative *returned-loan* fines exceed $10.
- **Reservations only make sense when no copies are available**; the API rejects reservation attempts while copies are in stock.
- **Auth tokens:** 7-day access tokens + a 30-day refresh token stored server-side per user (one active refresh token at a time). Registration and login return the same shape — both issue an access **and** refresh token (§5.5).
- **The transcription microservice is optional, unrelated infrastructure**, assumed to run locally on port 3001 alongside the API, and is only ever actually transcribing while explicitly started (§5.3).

---

## 4. Implemented Features

**Auth & users**
- Register / login with bcrypt-hashed passwords, JWT access + refresh tokens (both now issued consistently on register *and* login), refresh-token rotation endpoint
- Forgot/reset password via emailed time-limited token (enumeration-safe response)
- Role-based access control: `MEMBER`, `LIBRARIAN`, `ADMIN`
- Admin: list/get/update-role/update-borrow-limit/soft-delete users, list & unsuspend suspended users

**Books**
- CRUD with soft delete + restore + permanent (hard) delete, guarded against deleting books with existing history
- AI-generated catalog summaries on create, with a regenerate endpoint and per-user rate limiting
- Full-text search — SQLite FTS5, or a portable ILIKE fallback on other databases — plus filter/sort/paginate by title/author/genre/availability
- Popular books (by loan count) and personalized recommendations (collaborative filtering via co-borrowers)
- Reviews & ratings (1–5, one per user per book, average rating on book detail)
- Response caching with targeted invalidation on writes

**Borrowing**
- Borrow with existence/soft-delete check, active-loan dedup, suspension check, per-user max-borrow-limit enforcement, and race-condition-safe copy decrement
- Return with automatic overdue fine calculation, oldest-reservation auto-fulfillment + correctly-titled notification email, and auto-suspension past a cumulative fine threshold
- "My loans" and admin "overdue loans" views

**Reservations**
- Create via JSON body (consistent with the borrow endpoint), only when out of stock and the book isn't soft-deleted; list mine; cancel; FIFO fulfillment on return

**Admin & analytics**
- CSV book import (row-level error reporting) and CSV loan export
- Dashboard stats (users/books/active & overdue loans/reservations)
- Audit event log with filters, search analytics (top queries, volume, avg. results) over a rolling window
- Manual "check overdue now" trigger (in addition to the hourly scheduled job)

**Cross-cutting**
- Global rate limiting (100 req/min/IP) and `Idempotency-Key` support on mutating requests
- Centralized error handler: duplicate-key → 409; everything else → 500 with a generic message by default (raw detail only when `DEBUG=true`)
- Configurable CORS allow-list (defaults to `*` for local dev)
- Structured audit logging (`events` table) on nearly every write endpoint
- Optional live speech-to-text microservice (Deepgram), proxied from `/api/transcribe/*`, that only transcribes while explicitly started

---

## AI Usage Statement

As per the assignment policy, AI was used during implementation for:
- Code generation (boilerplate, endpoints, use cases, repositories)
- Debugging (race conditions, import errors, middleware wiring)
- Architecture suggestions (Clean Architecture, event bus, repository pattern, idempotency)

All AI-generated code was reviewed, tested, and integrated into a cohesive.

---