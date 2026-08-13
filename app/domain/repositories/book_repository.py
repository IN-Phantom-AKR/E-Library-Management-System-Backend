from abc import ABC, abstractmethod
from typing import Optional
from app.models import Book

class BookRepository(ABC):
    @abstractmethod
    def get_by_id(self, book_id: str) -> Optional[Book]:
        pass

    @abstractmethod
    def decrement_available_copies(self, book_id: str) -> int:
        pass

    @abstractmethod
    def increment_available_copies(self, book_id: str) -> None:
        pass