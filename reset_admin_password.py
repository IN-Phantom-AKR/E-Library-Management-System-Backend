from app.core.database import get_db
from app.core.security import hash_password
from app.models import User

NEW_PASSWORD = "TestAdmin123!"
ADMIN_EMAIL = "admin@library.com"

with get_db() as db:
    user = db.query(User).filter(User.email == ADMIN_EMAIL).first()
    if user:
        user.password_hash = hash_password(NEW_PASSWORD)
        db.commit()
        print(f"Password reset for {user.email} -> {NEW_PASSWORD}")
    else:
        print(f"No user found with email {ADMIN_EMAIL} - check SEED_ADMIN_EMAIL in your .env")