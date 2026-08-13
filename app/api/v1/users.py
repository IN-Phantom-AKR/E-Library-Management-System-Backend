from fastapi import APIRouter, Depends, HTTPException
from datetime import datetime
from app.core.database import get_db
from app.models import User, Loan, Reservation, Review
from app.schemas import UserUpdateRole, UserUpdateMaxBorrows
from app.middleware.auth import get_current_user, require_roles
from app.services.cache_service import cache_del_pattern

router = APIRouter(prefix="/users", tags=["Users"])

@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "max_borrows": user.max_borrows, "suspended": user.suspended}

@router.get("/me/activity")
def my_activity(user: User = Depends(get_current_user)):
    with get_db() as db:
        loans = db.query(Loan).filter(Loan.user_id == user.id).order_by(Loan.checkout_date.desc()).limit(10).all()
        reservations = db.query(Reservation).filter(Reservation.user_id == user.id).order_by(Reservation.created_at.desc()).limit(10).all()
        reviews = db.query(Review).filter(Review.user_id == user.id).order_by(Review.created_at.desc()).limit(10).all()

        return {
            "recent_loans": [
                {"id": l.id, "book_id": l.book_id, "status": l.status, "due_date": l.due_date}
                for l in loans
            ],
            "recent_reservations": [
                {"id": r.id, "book_id": r.book_id, "status": r.status}
                for r in reservations
            ],
            "recent_reviews": [
                {"id": r.id, "book_id": r.book_id, "rating": r.rating, "comment": r.comment}
                for r in reviews
            ]
        }

@router.get("/", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def list_users():
    with get_db() as db:
        users = db.query(User).filter(User.deleted_at.is_(None)).order_by(User.created_at.desc()).all()
        return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "created_at": u.created_at, "suspended": u.suspended} for u in users]

@router.get("/suspended", dependencies=[Depends(require_roles(["ADMIN", "LIBRARIAN"]))])
def list_suspended_users():
    with get_db() as db:
        users = db.query(User).filter(User.suspended == True, User.deleted_at.is_(None)).all()
        return [{"id": u.id, "name": u.name, "email": u.email, "suspension_reason": u.suspension_reason} for u in users]

@router.get("/{user_id}")
def get_user(user_id: str, current: User = Depends(require_roles(["ADMIN", "LIBRARIAN"]))):
    with get_db() as db:
        user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
        if not user:
            raise HTTPException(404, "User not found")
        return {"id": user.id, "name": user.name, "email": user.email, "role": user.role, "suspended": user.suspended}

@router.patch("/{user_id}/role")
def update_role(user_id: str, data: UserUpdateRole, current: User = Depends(require_roles(["ADMIN"]))):
    if data.role not in ["MEMBER", "LIBRARIAN", "ADMIN"]:
        raise HTTPException(400, "Invalid role")
    with get_db() as db:
        user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
        if not user:
            raise HTTPException(404, "User not found")
        user.role = data.role
        db.commit()
        cache_del_pattern("users:*")
        return {"id": user.id, "role": user.role}

@router.patch("/{user_id}/max-borrows", dependencies=[Depends(require_roles(["ADMIN"]))])
def update_max_borrows(user_id: str, data: UserUpdateMaxBorrows, current: User = Depends(require_roles(["ADMIN"]))):
    if data.max_borrows < 1:
        raise HTTPException(400, "max_borrows must be at least 1")
    with get_db() as db:
        user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
        if not user:
            raise HTTPException(404, "User not found")
        user.max_borrows = data.max_borrows
        db.commit()
        return {"id": user.id, "max_borrows": user.max_borrows}

@router.delete("/{user_id}", dependencies=[Depends(require_roles(["ADMIN"]))])
def delete_user(user_id: str, current: User = Depends(require_roles(["ADMIN"]))):
    with get_db() as db:
        user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
        if not user:
            raise HTTPException(404, "User not found")
        if user.id == current.id:
            raise HTTPException(400, "Cannot delete yourself")
        user.deleted_at = datetime.utcnow()
        db.commit()
        return {"status": "user soft deleted"}