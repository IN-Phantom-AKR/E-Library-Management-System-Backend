from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, text, or_
from datetime import datetime
import time
from collections import defaultdict

from app.core.database import get_db, IS_SQLITE
from app.models import Book, Review, Loan, Reservation, SearchLog, User
from app.schemas import BookCreate, BookUpdate, ReviewCreate
from app.middleware.auth import get_current_user, require_roles
from app.services.cache_service import cache_get, cache_set, cache_del_pattern
from app.services.ai_service import generate_ai_summary
from app.services.event_service import log_event
from app.core.event_bus import EventBus   # <-- NEW IMPORT
import uuid

router = APIRouter(prefix="/books", tags=["Books"])

# AI rate limiter
ai_requests = defaultdict(list)
AI_WINDOW = 3600
AI_MAX = 5

def check_ai_rate_limit(user_id: str):
    now = time.time()
    ai_requests[user_id] = [t for t in ai_requests[user_id] if now - t < AI_WINDOW]
    if len(ai_requests[user_id]) >= AI_MAX:
        raise HTTPException(429, f"Too many AI requests. Limit: {AI_MAX} per hour.")
    ai_requests[user_id].append(now)

# ---------- CREATE ----------
@router.post("/")
def create_book(request: Request, book_data: BookCreate, user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    check_ai_rate_limit(user.id)

    with get_db() as db:
        new_book = Book(
            id=str(uuid.uuid4()),
            title=book_data.title,
            author=book_data.author,
            description=book_data.description,
            genre=book_data.genre,
            isbn=book_data.isbn,
            total_copies=book_data.total_copies,
            available_copies=book_data.total_copies
        )
        db.add(new_book)
        db.commit()
        db.refresh(new_book)
        summary = generate_ai_summary(new_book.title, new_book.author, new_book.description)
        if summary:
            new_book.ai_summary = summary
            db.commit()

        log_event(
            user_id=user.id,
            action="CREATE_BOOK",
            resource_type="BOOK",
            resource_id=new_book.id,
            details={"title": new_book.title},
            ip=request.client.host if request.client else None
        )

        # ---- EVENT PUBLISH ----
        EventBus.publish("BOOK_CREATED", {
            "book_id": new_book.id,
            "title": new_book.title,
            "author": new_book.author
        })

        return {"id": new_book.id, "title": new_book.title, "ai_summary": new_book.ai_summary}

# ---------- LIST ----------
@router.get("/")
def list_books(
    request: Request,
    q: str = None,
    title: str = None,
    author: str = None,
    genre: str = None,
    page: int = 1,
    limit: int = 10,
    sort_by: str = None,
    available: bool = None,
):
    cache_key = f"books:list:{q}:{title}:{author}:{genre}:{page}:{limit}:{sort_by}:{available}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    with get_db() as db:
        if q and IS_SQLITE:
            # SQLite FTS5 full-text search (fast, ranked). Only valid against
            # the SQLite backend - see the ILIKE fallback below for other DBs.
            count_stmt = text("""
                SELECT COUNT(*)
                FROM books
                JOIN books_fts ON books_fts.rowid = books.rowid
                WHERE books.deleted_at IS NULL AND books_fts MATCH :q
            """)
            total = db.execute(count_stmt, {"q": q}).scalar()

            stmt = text("""
                SELECT books.id, books.title, books.author, books.genre, books.isbn,
                       books.description, books.total_copies, books.available_copies,
                       books.ai_summary
                FROM books
                JOIN books_fts ON books_fts.rowid = books.rowid
                WHERE books.deleted_at IS NULL AND books_fts MATCH :q
                ORDER BY rank
                LIMIT :limit OFFSET :offset
            """)
            rows = db.execute(
                stmt,
                {"q": q, "limit": limit, "offset": (page-1)*limit}
            ).fetchall()

            books = [
                {
                    "id": row.id,
                    "title": row.title,
                    "author": row.author,
                    "genre": row.genre,
                    "isbn": row.isbn,
                    "description": row.description,
                    "total_copies": row.total_copies,
                    "available_copies": row.available_copies,
                    "ai_summary": row.ai_summary,
                }
                for row in rows
            ]
        elif q:
            # Non-SQLite (e.g. Postgres) fallback: no FTS5 support, so search
            # with a simple case-insensitive substring match instead. Less
            # capable than FTS5 (no ranking/stemming) but works on any DB.
            like = f"%{q}%"
            search_filter = Book.deleted_at.is_(None) & or_(
                Book.title.ilike(like),
                Book.author.ilike(like),
                Book.description.ilike(like),
            )
            base_query = db.query(Book).filter(search_filter)
            total = base_query.count()
            rows = base_query.order_by(Book.title).offset((page-1)*limit).limit(limit).all()

            books = [
                {
                    "id": b.id,
                    "title": b.title,
                    "author": b.author,
                    "genre": b.genre,
                    "isbn": b.isbn,
                    "description": b.description,
                    "total_copies": b.total_copies,
                    "available_copies": b.available_copies,
                    "ai_summary": b.ai_summary,
                }
                for b in rows
            ]
        else:
            query = db.query(Book).filter(Book.deleted_at.is_(None))
            if title:
                query = query.filter(Book.title.contains(title))
            if author:
                query = query.filter(Book.author.contains(author))
            if genre:
                query = query.filter(Book.genre.contains(genre))
            if available is True:
                query = query.filter(Book.available_copies > 0)
            total = query.count()
            if sort_by == "title":
                query = query.order_by(Book.title)
            elif sort_by == "author":
                query = query.order_by(Book.author)
            else:
                query = query.order_by(Book.created_at.desc())
            books = query.offset((page-1)*limit).limit(limit).all()
            books = [
                {
                    "id": b.id,
                    "title": b.title,
                    "author": b.author,
                    "genre": b.genre,
                    "isbn": b.isbn,
                    "description": b.description,
                    "total_copies": b.total_copies,
                    "available_copies": b.available_copies,
                    "ai_summary": b.ai_summary,
                }
                for b in books
            ]

        result = {
            "data": books,
            "pagination": {"page": page, "limit": limit, "total": total, "total_pages": (total + limit - 1)//limit}
        }
        cache_set(cache_key, result, 30)

        search_term = q or f"{title or ''} {author or ''} {genre or ''}".strip()
        if search_term:
            try:
                user_id = getattr(request.state, 'user_id', None)
                search_log = SearchLog(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    query=search_term,
                    result_count=len(books),
                    ip_address=request.client.host if request.client else None
                )
                db.add(search_log)
                db.commit()
            except Exception as e:
                print(f"Search log error: {e}")

        return result

# ---------- POPULAR ----------
@router.get("/popular")
def popular_books():
    with get_db() as db:
        books = db.query(Book, func.count(Loan.id).label("loan_count"))\
            .filter(Book.deleted_at.is_(None))\
            .outerjoin(Loan, Loan.book_id == Book.id)\
            .group_by(Book.id)\
            .order_by(func.count(Loan.id).desc())\
            .limit(10).all()
        return [{"id": b.id, "title": b.title, "author": b.author, "loan_count": count} for b, count in books]

# ---------- RECOMMENDATIONS ----------
@router.get("/recommendations")
def get_recommendations(
    limit: int = 5,
    user: User = Depends(get_current_user)
):
    with get_db() as db:
        user_books = db.query(Loan.book_id).filter(
            Loan.user_id == user.id,
            Loan.status == "RETURNED"
        ).subquery()

        similar_users = db.query(Loan.user_id).filter(
            Loan.book_id.in_(user_books),
            Loan.user_id != user.id
        ).distinct().subquery()

        recommended_books = db.query(
            Book,
            func.count(Loan.id).label("borrow_count")
        ).join(Loan, Loan.book_id == Book.id)\
         .filter(
             Loan.user_id.in_(similar_users),
             ~Book.id.in_(user_books),
             Book.deleted_at.is_(None)
         )\
         .group_by(Book.id)\
         .order_by(func.count(Loan.id).desc())\
         .limit(limit).all()

        return [
            {
                "id": b.id,
                "title": b.title,
                "author": b.author,
                "description": b.description,
                "borrow_count": count,
            }
            for b, count in recommended_books
        ]

# ---------- GET BY ID ----------
@router.get("/{book_id}")
def get_book(book_id: str):
    cache_key = f"books:detail:{book_id}"
    cached = cache_get(cache_key)
    if cached:
        return cached

    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or deleted")
        reviews = db.query(Review).filter(Review.book_id == book_id).all()
        avg = sum(r.rating for r in reviews) / len(reviews) if reviews else None
        result = {
            "id": book.id, "title": book.title, "author": book.author,
            "genre": book.genre, "isbn": book.isbn, "description": book.description,
            "total_copies": book.total_copies, "available_copies": book.available_copies,
            "ai_summary": book.ai_summary, "average_rating": avg, "review_count": len(reviews)
        }
        cache_set(cache_key, result, 300)
        return result

# ---------- UPDATE ----------
@router.put("/{book_id}", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def update_book(request: Request, book_id: str, update: BookUpdate, user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or deleted")
        for key, val in update.dict(exclude_unset=True).items():
            setattr(book, key, val)
        db.commit()
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{book_id}")

        log_event(
            user_id=user.id,
            action="UPDATE_BOOK",
            resource_type="BOOK",
            resource_id=book_id,
            details={"title": book.title},
            ip=request.client.host if request.client else None
        )

        return {"id": book.id, "title": book.title, "author": book.author}

# ---------- SOFT DELETE ----------
@router.delete("/{book_id}", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def delete_book(request: Request, book_id: str, user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or already deleted")
        book.deleted_at = datetime.utcnow()
        db.commit()
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{book_id}")

        log_event(
            user_id=user.id,
            action="DELETE_BOOK",
            resource_type="BOOK",
            resource_id=book_id,
            details={"title": book.title, "soft_delete": True},
            ip=request.client.host if request.client else None
        )

        return {"status": "soft deleted"}

# ---------- RESTORE ----------
@router.post("/{book_id}/restore", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def restore_book(request: Request, book_id: str, user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_not(None)).first()
        if not book:
            raise HTTPException(404, "Deleted book not found")
        book.deleted_at = None
        db.commit()
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{book_id}")

        log_event(
            user_id=user.id,
            action="RESTORE_BOOK",
            resource_type="BOOK",
            resource_id=book_id,
            details={"title": book.title},
            ip=request.client.host if request.client else None
        )

        return {"status": "restored"}

# ---------- PERMANENT DELETE ----------
@router.delete("/{book_id}/permanent", dependencies=[Depends(require_roles(["ADMIN"]))])
def permanent_delete_book(request: Request, book_id: str, user=Depends(require_roles(["ADMIN"]))):
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id).first()
        if not book:
            raise HTTPException(404, "Book not found")

        # Guard against orphaning loans/reservations/reviews that still
        # reference this book_id (there's no ON DELETE CASCADE on those FKs).
        has_loans = db.query(Loan).filter(Loan.book_id == book_id).first() is not None
        has_reservations = db.query(Reservation).filter(Reservation.book_id == book_id).first() is not None
        has_reviews = db.query(Review).filter(Review.book_id == book_id).first() is not None
        if has_loans or has_reservations or has_reviews:
            raise HTTPException(
                409,
                "Cannot permanently delete a book with existing loans, reservations, "
                "or reviews. Soft delete it instead (DELETE /books/{book_id})."
            )

        db.delete(book)
        db.commit()
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{book_id}")

        log_event(
            user_id=user.id,
            action="PERMANENT_DELETE",
            resource_type="BOOK",
            resource_id=book_id,
            details={"title": book.title},
            ip=request.client.host if request.client else None
        )

        return {"status": "permanently deleted"}

# ---------- REGENERATE AI ----------
@router.post("/{book_id}/summary/regenerate", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def regenerate_summary(book_id: str, user=Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    check_ai_rate_limit(user.id)

    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or deleted")
        summary = generate_ai_summary(book.title, book.author, book.description)
        if summary is None:
            raise HTTPException(502, "AI service unavailable or failed")
        book.ai_summary = summary
        db.commit()
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{book_id}")
        return {"id": book.id, "ai_summary": summary}

# ---------- REVIEWS ----------
@router.get("/{book_id}/reviews")
def list_reviews(book_id: str):
    with get_db() as db:
        reviews = db.query(Review).filter(Review.book_id == book_id).all()
        return [
            {
                "id": r.id,
                "user_id": r.user_id,
                "rating": r.rating,
                "comment": r.comment,
                "created_at": r.created_at
            }
            for r in reviews
        ]

@router.post("/{book_id}/reviews", dependencies=[Depends(get_current_user)])
def create_review(book_id: str, review_data: ReviewCreate, user=Depends(get_current_user)):
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or deleted")
        existing = db.query(Review).filter(
            Review.user_id == user.id,
            Review.book_id == book_id
        ).first()
        if existing:
            existing.rating = review_data.rating
            existing.comment = review_data.comment
        else:
            new_review = Review(
                id=str(uuid.uuid4()),
                user_id=user.id,
                book_id=book_id,
                rating=review_data.rating,
                comment=review_data.comment
            )
            db.add(new_review)
        db.commit()
        cache_del_pattern(f"books:detail:{book_id}")
        return {"status": "review saved"}
