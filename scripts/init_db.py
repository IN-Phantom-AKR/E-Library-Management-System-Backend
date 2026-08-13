import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import engine, Base, IS_SQLITE
from app.models import User, Book, Loan, Reservation, Review, Event, SearchLog

def init_db():
    Base.metadata.create_all(bind=engine)
    print("All tables created successfully.")
    print("Tables: users, books, loans, reservations, reviews, events, search_logs")

    if IS_SQLITE:
        from scripts.init_fts import init_fts
        init_fts()
    else:
        print("Non-SQLite database detected - skipping FTS5 setup. "
              "Book search will use the ILIKE fallback automatically.")

if __name__ == "__main__":
    init_db()
