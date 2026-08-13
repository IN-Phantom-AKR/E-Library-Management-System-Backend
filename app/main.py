from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import os

from app.middleware.error_handler import error_handler
from app.middleware.rate_limit import rate_limit_middleware
from app.middleware.idempotency import idempotency_middleware
from app.core.database import Base, engine
from app.core.event_bus import EventBus
from app.core.config import settings
from app.api.v1 import auth, users, books, loans, reservations, admin, transcribe

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="E-Library Management System API",
    version="1.0.0",
    description="""
E-Library Management System

This API powers a modern digital library with:

- Authentication – JWT with refresh tokens, Role-Based Access Control (MEMBER, LIBRARIAN, ADMIN)
- Book Management – CRUD, AI-generated summaries (OpenAI), full-text search (SQLite FTS5, ILIKE fallback on other DBs)
- Borrowing & Returns – atomic inventory updates (race-condition safe), overdue fines
- Waitlist/Reservations – FIFO queue, auto-fulfillment on return
- Reviews & Ratings – one review per user per book
- Analytics – search logs, audit trail (event logging), admin stats
- Resilience – idempotency (Idempotency-Key), rate limiting (100 req/min)
- AI Features – book summaries with graceful fallback, regeneration endpoint
""",
    contact={
        "name": "E-Library Team",
        "email": "admin@library.com",
    },
    license_info={
        "name": "MIT License",
    },
    docs_url="/docs",
    redoc_url="/redoc",
)

# CORS origins are configurable via ALLOWED_ORIGINS ("*" or a comma-separated
# list). "*" is fine for local development but should be restricted to real
# origins before deploying anywhere reachable by untrusted clients.
_origins = (
    ["*"]
    if settings.ALLOWED_ORIGINS.strip() == "*"
    else [o.strip() for o in settings.ALLOWED_ORIGINS.split(",") if o.strip()]
)
app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"])

# Rate limiting
app.middleware("http")(rate_limit_middleware)

# Idempotency
app.middleware("http")(idempotency_middleware)

# ---------- EVENT HANDLERS ----------
def on_book_created(event):
    print(f"[Event] Book created: {event.payload['title']} (ID: {event.payload['book_id']})")

def on_loan_created(event):
    print(f"[Event] Book borrowed: {event.payload['book_id']} by user {event.payload['user_id']}")

def on_book_returned(event):
    print(f"[Event] Book returned: {event.payload['book_id']} by user {event.payload['user_id']}")

EventBus.subscribe("BOOK_CREATED", on_book_created)
EventBus.subscribe("LOAN_CREATED", on_loan_created)
EventBus.subscribe("BOOK_RETURNED", on_book_returned)

# Routers
app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(books.router, prefix="/api")
app.include_router(loans.router, prefix="/api")
app.include_router(reservations.router, prefix="/api")
app.include_router(admin.router, prefix="/api")
app.include_router(transcribe.router, prefix="/api")

@app.get("/health")
def health():
    return {"status": "ok", "service": "e-library"}

app.add_exception_handler(Exception, error_handler)

# ---------- BACKGROUND SCHEDULER (for overdue notifications) ----------
from apscheduler.schedulers.background import BackgroundScheduler
from app.services.notification_service import check_overdue_loans

def start_scheduler():
    scheduler = BackgroundScheduler()
    scheduler.add_job(check_overdue_loans, 'interval', hours=1, id='overdue_check')
    scheduler.start()
    print("Scheduler started – checking overdue loans every hour.")

if not os.environ.get('PYCHARM_HOSTED') and not os.environ.get('WERKZEUG_RUN_MAIN'):
    start_scheduler()
