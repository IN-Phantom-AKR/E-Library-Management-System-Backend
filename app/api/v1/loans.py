from fastapi import APIRouter, Depends, HTTPException, Request
from datetime import datetime
from app.core.database import get_db
from app.models import User, Loan
from app.schemas import BorrowRequest
from app.middleware.auth import get_current_user, require_roles
from app.services.cache_service import cache_del_pattern
from app.services.event_service import log_event
from app.infrastructure.repositories.sqlalchemy_repositories import (
    SQLAlchemyBookRepository,
    SQLAlchemyLoanRepository
)
from app.application.use_cases.borrow_book import BorrowBookUseCase
from app.application.use_cases.return_book import ReturnBookUseCase

router = APIRouter(prefix="/loans", tags=["Loans"])

@router.post("/borrow")
def borrow_book(request: Request, borrow: BorrowRequest, user: User = Depends(get_current_user)):
    with get_db() as db:
        book_repo = SQLAlchemyBookRepository(db)
        loan_repo = SQLAlchemyLoanRepository(db)
        use_case = BorrowBookUseCase(book_repo, loan_repo)
        result = use_case.execute(user, borrow.book_id)
        db.commit()

        log_event(
            user_id=user.id,
            action="BORROW",
            resource_type="BOOK",
            resource_id=borrow.book_id,
            details={"loan_id": result["id"]},
            ip=request.client.host if request.client else None
        )
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{borrow.book_id}")
        return result

@router.post("/{loan_id}/return")
def return_book(request: Request, loan_id: str, user: User = Depends(get_current_user)):
    with get_db() as db:
        book_repo = SQLAlchemyBookRepository(db)
        loan_repo = SQLAlchemyLoanRepository(db)
        use_case = ReturnBookUseCase(book_repo, loan_repo, db)
        result = use_case.execute(user, loan_id)
        db.commit()

        log_event(
            user_id=user.id,
            action="RETURN",
            resource_type="BOOK",
            resource_id=loan_id,
            details={"loan_id": loan_id, "fine": result["fine"]},
            ip=request.client.host if request.client else None
        )
        cache_del_pattern("books:list:")
        cache_del_pattern(f"books:detail:{loan_id}")
        return result

@router.get("/mine")
def my_loans(user: User = Depends(get_current_user)):
    with get_db() as db:
        loans = db.query(Loan).filter(Loan.user_id == user.id).order_by(Loan.checkout_date.desc()).all()
        return [
            {
                "id": l.id,
                "book_id": l.book_id,
                "checkout_date": l.checkout_date,
                "due_date": l.due_date,
                "return_date": l.return_date,
                "status": l.status,
                "fine_amount": l.fine_amount,
            }
            for l in loans
        ]

@router.get("/overdue", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def overdue_loans():
    with get_db() as db:
        loans = db.query(Loan).filter(Loan.status == "ACTIVE", Loan.due_date < datetime.utcnow()).all()
        return [
            {
                "id": l.id,
                "user_id": l.user_id,
                "book_id": l.book_id,
                "due_date": l.due_date,
                "fine_amount": l.fine_amount,
            }
            for l in loans
        ]