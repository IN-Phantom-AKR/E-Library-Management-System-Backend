from datetime import datetime
from app.core.database import get_db
from app.models import Loan, User, Book
from app.services.email_service import send_email

def check_overdue_loans():
    """Check overdue loans and send email notifications."""
    with get_db() as db:
        overdue_loans = db.query(Loan).filter(
            Loan.status == "ACTIVE",
            Loan.due_date < datetime.utcnow()
        ).all()
        
        notified = 0
        for loan in overdue_loans:
            user = db.query(User).filter(
                User.id == loan.user_id, 
                User.deleted_at.is_(None)
            ).first()
            book = db.query(Book).filter(
                Book.id == loan.book_id, 
                Book.deleted_at.is_(None)
            ).first()
            
            if user and book:
                days = (datetime.utcnow() - loan.due_date).days
                subject = f"Overdue Book: {book.title}"
                body = f"""Dear {user.name},

Your loan of "{book.title}" is {days} day(s) overdue.
Please return it as soon as possible to avoid additional fines.

Thank you,
E-Library Team
"""
                send_email(user.email, subject, body)
                notified += 1
                
        return {"notified": notified}