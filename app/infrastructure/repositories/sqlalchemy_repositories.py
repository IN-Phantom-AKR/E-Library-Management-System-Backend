from sqlalchemy import text
from datetime import datetime
import uuid
from app.domain.repositories.book_repository import BookRepository
from app.domain.repositories.loan_repository import LoanRepository
from app.models import Book, Loan, Reservation

class SQLAlchemyBookRepository(BookRepository):
    def __init__(self, db):
        self.db = db

    def get_by_id(self, book_id: str):
        return self.db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()

    def decrement_available_copies(self, book_id: str) -> int:
        result = self.db.execute(
            text("UPDATE books SET available_copies = available_copies - 1 WHERE id = :book_id AND available_copies > 0"),
            {"book_id": book_id}
        )
        return result.rowcount

    def increment_available_copies(self, book_id: str) -> None:
        self.db.execute(
            text("UPDATE books SET available_copies = available_copies + 1 WHERE id = :book_id"),
            {"book_id": book_id}
        )

class SQLAlchemyLoanRepository(LoanRepository):
    def __init__(self, db):
        self.db = db

    def create(self, user_id: str, book_id: str, due_date: datetime) -> Loan:
        loan = Loan(
            id=str(uuid.uuid4()),   # <-- FIXED
            user_id=user_id,
            book_id=book_id,
            due_date=due_date
        )
        self.db.add(loan)
        self.db.flush()
        return loan

    def get_by_id(self, loan_id: str):
        return self.db.query(Loan).filter(Loan.id == loan_id).first()

    def get_active_loan(self, user_id: str, book_id: str):
        return self.db.query(Loan).filter(
            Loan.user_id == user_id,
            Loan.book_id == book_id,
            Loan.status == "ACTIVE"
        ).first()

    def count_active_loans(self, user_id: str) -> int:
        return self.db.query(Loan).filter(Loan.user_id == user_id, Loan.status == "ACTIVE").count()

    def update(self, loan: Loan) -> None:
        self.db.flush()

    def get_oldest_reservation(self, book_id: str):
        return self.db.query(Reservation).filter(
            Reservation.book_id == book_id,
            Reservation.status == "WAITING"
        ).order_by(Reservation.created_at).first()