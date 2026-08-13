from fastapi import APIRouter, Depends, HTTPException
from app.core.database import get_db
from app.models import Book, Reservation, User
from app.schemas import ReservationCreate, ReservationOut
from app.middleware.auth import get_current_user
import uuid

router = APIRouter(prefix="/reservations", tags=["Reservations"])

@router.post("/")
def create_reservation(reservation: ReservationCreate, user: User = Depends(get_current_user)):
    book_id = reservation.book_id
    with get_db() as db:
        book = db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()
        if not book:
            raise HTTPException(404, "Book not found or deleted")
        if book.available_copies > 0:
            raise HTTPException(400, "Copies are available — borrow instead of reserving")
        existing = db.query(Reservation).filter(
            Reservation.user_id == user.id,
            Reservation.book_id == book_id,
            Reservation.status == "WAITING"
        ).first()
        if existing:
            raise HTTPException(409, "You already have a pending reservation for this book")
        new_reservation = Reservation(
            id=str(uuid.uuid4()),
            user_id=user.id,
            book_id=book_id
        )
        db.add(new_reservation)
        db.commit()
        db.refresh(new_reservation)
        return {"id": new_reservation.id, "book_id": new_reservation.book_id, "status": new_reservation.status}

@router.get("/mine")
def my_reservations(user: User = Depends(get_current_user)):
    with get_db() as db:
        reservations = db.query(Reservation).filter(
            Reservation.user_id == user.id
        ).order_by(Reservation.created_at.desc()).all()
        return [
            {
                "id": r.id,
                "book_id": r.book_id,
                "status": r.status,
                "created_at": r.created_at
            }
            for r in reservations
        ]

@router.delete("/{reservation_id}")
def cancel_reservation(reservation_id: str, user: User = Depends(get_current_user)):
    with get_db() as db:
        reservation = db.query(Reservation).filter(Reservation.id == reservation_id).first()
        if not reservation:
            raise HTTPException(404, "Reservation not found")
        if reservation.user_id != user.id:
            raise HTTPException(403, "Not your reservation")
        reservation.status = "CANCELLED"
        db.commit()
        return {"status": "cancelled"}
