import os
import sys
import uuid
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import get_db
from app.models import User
from app.core.security import hash_password

def seed():
    email = os.getenv("SEED_ADMIN_EMAIL", "admin@library.com")
    password = os.getenv("SEED_ADMIN_PASSWORD", "admin123")
    with get_db() as db:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print("Admin already exists.")
            return
        admin = User(
            id=str(uuid.uuid4()),
            name="System Admin",
            email=email,
            password_hash=hash_password(password),
            role="ADMIN"
        )
        db.add(admin)
        db.commit()
        print(f"Admin created: {email} / {password}")

if __name__ == "__main__":
    seed()