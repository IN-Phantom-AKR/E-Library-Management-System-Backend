import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.core.database import engine, IS_SQLITE

def init_fts():
    if not IS_SQLITE:
        raise RuntimeError(
            "init_fts() uses SQLite FTS5 syntax and can only run against a "
            "sqlite DATABASE_URL. The book-search endpoint falls back to a "
            "plain ILIKE query automatically on other databases, so this "
            "step can simply be skipped there."
        )
    with engine.connect() as conn:
        conn.execute(text("""
            CREATE VIRTUAL TABLE IF NOT EXISTS books_fts USING fts5(
                title,
                author,
                description,
                content='books',
                content_rowid='rowid'
            );
        """))
        conn.commit()

        conn.execute(text("""
            INSERT OR REPLACE INTO books_fts(rowid, title, author, description)
            SELECT rowid, title, author, description FROM books WHERE deleted_at IS NULL;
        """))
        conn.commit()
        print("FTS5 virtual table created and populated.")

        conn.execute(text("""
            CREATE TRIGGER IF NOT EXISTS books_ai AFTER INSERT ON books
            BEGIN
                INSERT INTO books_fts(rowid, title, author, description)
                VALUES (new.rowid, new.title, new.author, new.description);
            END;
        """))
        conn.execute(text("""
            CREATE TRIGGER IF NOT EXISTS books_au AFTER UPDATE ON books
            BEGIN
                UPDATE books_fts SET
                    title = new.title,
                    author = new.author,
                    description = new.description
                WHERE rowid = new.rowid;
            END;
        """))
        conn.execute(text("""
            CREATE TRIGGER IF NOT EXISTS books_ad AFTER DELETE ON books
            BEGIN
                DELETE FROM books_fts WHERE rowid = old.rowid;
            END;
        """))
        conn.commit()
        print("Sync triggers created.")

if __name__ == "__main__":
    init_fts()
