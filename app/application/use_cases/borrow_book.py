from datetime import datetime, timedelta
from fastapi import HTTPException
from app.core.config import settings
from app.core.event_bus import EventBus
from app.domain.repositories.book_repository import BookRepository
from app.domain.repositories.loan_repository import LoanRepository
from app.models import User

class BorrowBookUseCase:
    def __init__(self, book_repo: BookRepository, loan_repo: LoanRepository):
        self.book_repo = book_repo
        self.loan_repo = loan_repo

    def execute(self, user: User, book_id: str) -> dict:
        # Confirm the book exists and isn't soft-deleted before doing anything
        # else - without this, decrement_available_copies() below can't tell
        # the difference between "doesn't exist" and "no copies left", and a
        # soft-deleted book with available_copies > 0 could still be borrowed.
        book = self.book_repo.get_by_id(book_id)
        if not book:
            raise HTTPException(404, "Book not found or deleted")

        # Existing active loan check
        existing = self.loan_repo.get_active_loan(user.id, book_id)
        if existing:
            raise HTTPException(409, "You already have an active loan for this book")

        # Suspension check
        if user.suspended:
            raise HTTPException(403, f"Account suspended: {user.suspension_reason or 'Contact admin'}")

        # Max borrow limit
        active_count = self.loan_repo.count_active_loans(user.id)
        if active_count >= user.max_borrows:
            raise HTTPException(400, f"You cannot borrow more than {user.max_borrows} books at a time")

        # Atomic decrement
        rows_updated = self.book_repo.decrement_available_copies(book_id)
        if rows_updated == 0:
            raise HTTPException(409, "No copies available. Reserve instead.")

        due_date = datetime.utcnow() + timedelta(days=settings.LOAN_PERIOD_DAYS)
        loan = self.loan_repo.create(user.id, book_id, due_date)

        # Publish event
        EventBus.publish("LOAN_CREATED", {
            "loan_id": loan.id,
            "book_id": book_id,
            "user_id": user.id
        })

        return {"id": loan.id, "book_id": loan.book_id, "due_date": loan.due_date}
