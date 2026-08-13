from fastapi import APIRouter, Depends, UploadFile, File, Response, HTTPException
from datetime import datetime, timedelta
from sqlalchemy import func
import csv, io, uuid
from app.core.database import get_db
from app.models import Book, Loan, User, Reservation, Event, SearchLog
from app.middleware.auth import require_roles
from app.services.ai_service import generate_ai_summary
from app.services.cache_service import cache_del_pattern

router = APIRouter(prefix="/admin", tags=["Admin"])

# ---------- IMPORT CSV ----------
@router.post("/import/books")
def import_books(file: UploadFile = File(...), user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    content = file.file.read().decode("utf-8")
    reader = csv.DictReader(io.StringIO(content))
    imported = 0
    failed = []
    with get_db() as db:
        for idx, row in enumerate(reader, start=2):
            try:
                title = row.get("title")
                author = row.get("author")
                description = row.get("description")
                copies = int(row.get("total_copies", 1))
                if not title or not author or not description:
                    raise ValueError("Missing required columns")
                book = Book(
                    id=str(uuid.uuid4()),
                    title=title,
                    author=author,
                    description=description,
                    genre=row.get("genre"),
                    isbn=row.get("isbn"),
                    total_copies=copies,
                    available_copies=copies
                )
                db.add(book)
                db.commit()
                db.refresh(book)
                summary = generate_ai_summary(book.title, book.author, book.description)
                if summary:
                    book.ai_summary = summary
                    db.commit()
                imported += 1
            except Exception as e:
                failed.append({"row": idx, "error": str(e)})
    cache_del_pattern("books:list:")
    return {"imported": imported, "failed": failed}

# ---------- EXPORT LOANS ----------
@router.get("/export/loans")
def export_loans(user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        loans = db.query(Loan).all()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["LoanID", "UserID", "BookID", "CheckoutDate", "DueDate", "ReturnDate", "Status", "FineAmount"])
        for l in loans:
            writer.writerow([l.id, l.user_id, l.book_id, l.checkout_date, l.due_date, l.return_date, l.status, l.fine_amount])
        return Response(content=output.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=loans.csv"})

# ---------- STATS ----------
@router.get("/stats")
def stats(user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        total_users = db.query(User).filter(User.deleted_at.is_(None)).count()
        total_books = db.query(Book).filter(Book.deleted_at.is_(None)).count()
        active_loans = db.query(Loan).filter(Loan.status == "ACTIVE").count()
        overdue_loans = db.query(Loan).filter(Loan.status == "ACTIVE", Loan.due_date < datetime.utcnow()).count()
        total_loans = db.query(Loan).count()
        waiting_reservations = db.query(Reservation).filter(Reservation.status == "WAITING").count()
        return {
            "total_users": total_users,
            "total_books": total_books,
            "active_loans": active_loans,
            "overdue_loans": overdue_loans,
            "total_loans": total_loans,
            "waiting_reservations": waiting_reservations
        }

# ---------- EVENTS ----------
@router.get("/events")
def get_events(
    action: str = None,
    user_id: str = None,
    resource_type: str = None,
    limit: int = 100,
    user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))
):
    with get_db() as db:
        query = db.query(Event).order_by(Event.created_at.desc())
        if action:
            query = query.filter(Event.action == action)
        if user_id:
            query = query.filter(Event.user_id == user_id)
        if resource_type:
            query = query.filter(Event.resource_type == resource_type)
        events = query.limit(min(limit, 500)).all()
        return [
            {
                "id": e.id,
                "user_id": e.user_id,
                "action": e.action,
                "resource_type": e.resource_type,
                "resource_id": e.resource_id,
                "details": e.details,
                "created_at": e.created_at,
            }
            for e in events
        ]

# ---------- SEARCH ANALYTICS ----------
@router.get("/search-analytics")
def search_analytics(
    days: int = 7,
    user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))
):
    cutoff = datetime.utcnow() - timedelta(days=days)

    with get_db() as db:
        top_searches = db.query(
            SearchLog.query,
            func.count(SearchLog.id).label("count")
        ).filter(SearchLog.created_at >= cutoff)\
         .group_by(SearchLog.query)\
         .order_by(func.count(SearchLog.id).desc())\
         .limit(20).all()

        total_searches = db.query(SearchLog).filter(SearchLog.created_at >= cutoff).count()
        avg_results = db.query(func.avg(SearchLog.result_count)).filter(
            SearchLog.created_at >= cutoff,
            SearchLog.result_count > 0
        ).scalar()

        return {
            "period_days": days,
            "total_searches": total_searches,
            "average_results": float(avg_results) if avg_results else 0,
            "top_searches": [{"query": q, "count": c} for q, c in top_searches],
        }

# ---------- OVERDUE NOTIFICATIONS ----------
@router.post("/notifications/check-overdue")
def check_overdue(user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    from app.services.notification_service import check_overdue_loans
    result = check_overdue_loans()
    return {"status": "overdue check completed", "notified": result["notified"]}

# ---------- UNSUSPEND USER ----------
@router.patch("/users/{user_id}/unsuspend", dependencies=[Depends(require_roles(["ADMIN"]))])
def unsuspend_user(user_id: str, current: User = Depends(require_roles(["ADMIN"]))):
    with get_db() as db:
        user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
        if not user:
            raise HTTPException(404, "User not found")
        user.suspended = False
        user.suspension_reason = None
        db.commit()
        return {"status": "User unsuspended"}

# NOTE: transcription control now lives solely under /api/transcribe
# (see app/api/v1/transcribe.py) - this router used to duplicate the same
# proxy call to the Deepgram service under /api/admin/transcribe.
