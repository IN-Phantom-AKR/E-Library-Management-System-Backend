import uuid
from datetime import datetime, timedelta
from fastapi import HTTPException, status

from app.core.database import get_db
from app.core.security import (
    hash_password, verify_password,
    create_access_token, create_refresh_token,
    generate_reset_token
)
from app.models import User
from app.services.email_service import send_email

def register_user(name: str, email: str, password: str):
    with get_db() as db:
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        hashed = hash_password(password)
        user = User(id=str(uuid.uuid4()), name=name, email=email, password_hash=hashed)
        db.add(user)
        db.commit()
        db.refresh(user)

        # Issue both tokens on registration, matching login_user()'s response
        # shape - previously a freshly-registered user had no refresh_token
        # until they logged in separately.
        refresh = create_refresh_token(user.id)
        user.refresh_token = refresh
        user.refresh_token_expires = datetime.utcnow() + timedelta(days=30)
        db.commit()

        access = create_access_token(user.id, user.role)
        return {
            "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role},
            "access_token": access,
            "refresh_token": refresh
        }

def login_user(email: str, password: str):
    with get_db() as db:
        user = db.query(User).filter(User.email == email, User.deleted_at.is_(None)).first()
        if not user or not verify_password(password, user.password_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
        
        # Generate and store refresh token
        refresh = create_refresh_token(user.id)
        refresh_exp = datetime.utcnow() + timedelta(days=30)
        user.refresh_token = refresh
        user.refresh_token_expires = refresh_exp
        db.commit()
        
        access = create_access_token(user.id, user.role)
        return {
            "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role},
            "access_token": access,
            "refresh_token": refresh
        }

def forgot_password(email: str) -> dict:
    with get_db() as db:
        user = db.query(User).filter(User.email == email, User.deleted_at.is_(None)).first()
        if not user:
            # Don't reveal if email exists (security)
            return {"message": "If that email exists, a reset link has been sent."}
        
        token = generate_reset_token()
        user.reset_token = token
        user.reset_token_expires = datetime.utcnow() + timedelta(hours=1)
        db.commit()
        
        # Send email with reset link
        reset_link = f"http://localhost:8000/reset-password?token={token}"
        subject = "Password Reset Request"
        body = f"""Hello {user.name},

You requested a password reset. Click the link below to set a new password:

{reset_link}

This link expires in 1 hour.

If you did not request this, please ignore this email.

E-Library Team
"""
        send_email(user.email, subject, body)
        return {"message": "If that email exists, a reset link has been sent."}

def reset_password(token: str, new_password: str) -> dict:
    if len(new_password) < 6:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Password must be at least 6 characters")
    
    with get_db() as db:
        user = db.query(User).filter(
            User.reset_token == token,
            User.reset_token_expires > datetime.utcnow(),
            User.deleted_at.is_(None)
        ).first()
        if not user:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired reset token")
        
        user.password_hash = hash_password(new_password)
        user.reset_token = None
        user.reset_token_expires = None
        db.commit()
        return {"message": "Password reset successfully"}
