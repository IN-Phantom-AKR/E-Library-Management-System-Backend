from datetime import datetime
from sqlalchemy import func
from fastapi import HTTPException
from app.core.config import settings
from app.core.event_bus import EventBus
from app.domain.repositories.book_repository import BookRepository
from app.domain.repositories.loan_repository import LoanRepository
from app.models import User, Loan
from app.services.email_service import send_email
from app.services.mailer import send_reservation_notification

SUSPENSION_THRESHOLD = 10.0

class ReturnBookUseCase:
    def __init__(self, book_repo: BookRepository, loan_repo: LoanRepository, db_session):
        self.book_repo = book_repo
        self.loan_repo = loan_repo
        self.db = db_session

    def execute(self, user: User, loan_id: str) -> dict:
        loan = self.loan_repo.get_by_id(loan_id)
        if not loan:
            raise HTTPException(404, "Loan not found")
        if loan.user_id != user.id:
            raise HTTPException(403, "Not your loan")
        if loan.status == "RETURNED":
            raise HTTPException(400, "Already returned")

        now = datetime.utcnow()
        fine = 0.0
        if now > loan.due_date:
            late_days = (now - loan.due_date).days
            fine = late_days * settings.FINE_PER_DAY

        loan.status = "RETURNED"
        loan.return_date = now
        loan.fine_amount = fine
        self.loan_repo.update(loan)

        self.book_repo.increment_available_copies(loan.book_id)

        # Look up the book once, used for the reservation-notification email below.
        book = self.book_repo.get_by_id(loan.book_id)

        # Fulfill oldest reservation
        reservation = self.loan_repo.get_oldest_reservation(loan.book_id)
        notified = None
        if reservation:
            reservation.status = "FULFILLED"
            self.db.commit()
            from app.models import User as UserModel
            user_data = self.db.query(UserModel).filter(UserModel.id == reservation.user_id).first()
            if user_data:
                # NOTE: send_reservation_notification expects (email, book_title) -
                # pass the resolved title, not the raw book_id.
                book_title = book.title if book else loan.book_id
                send_reservation_notification(user_data.email, book_title)
            notified = reservation.id

        # Auto-suspend if fines exceed threshold
        if fine > 0:
            total_fines = self.db.query(func.sum(Loan.fine_amount)).filter(
                Loan.user_id == user.id,
                Loan.status == "RETURNED",
                Loan.fine_amount > 0
            ).scalar() or 0
            if total_fines > SUSPENSION_THRESHOLD:
                user.suspended = True
                user.suspension_reason = f"Unpaid fines exceed ${SUSPENSION_THRESHOLD:.2f}."
                self.db.commit()
                send_email(
                    user.email,
                    "Account Suspended",
                    f"Dear {user.name}, your account is suspended due to unpaid fines."
                )

        EventBus.publish("BOOK_RETURNED", {
            "loan_id": loan_id,
            "book_id": loan.book_id,
            "user_id": user.id,
            "fine": fine
        })

        return {"loan_id": loan.id, "fine": fine, "fulfilled_reservation": notified}
