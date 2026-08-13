from sqlalchemy import text
from app.domain.repositories.book_repository import BookRepository
from app.models import Book

class SQLAlchemyBookRepository(BookRepository):
    def __init__(self, db_session):
        self.db = db_session

    def get_by_id(self, book_id: str):
        return self.db.query(Book).filter(Book.id == book_id, Book.deleted_at.is_(None)).first()

    def decrement_available_copies(self, book_id: str) -> int:
        result = self.db.execute(
            text("UPDATE books SET available_copies = available_copies - 1 WHERE id = :book_id AND available_copies > 0"),
            {"book_id": book_id}
        )
        return result.rowcount

    def increment_available_copies(self, book_id: str) -> None:
        self.db.execute(
            text("UPDATE books SET available_copies = available_copies + 1 WHERE id = :book_id"),
            {"book_id": book_id}
        )