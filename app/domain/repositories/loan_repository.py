from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime
from app.models import Loan, Reservation

class LoanRepository(ABC):
    @abstractmethod
    def create(self, user_id: str, book_id: str, due_date: datetime) -> Loan:
        pass

    @abstractmethod
    def get_by_id(self, loan_id: str) -> Optional[Loan]:
        pass

    @abstractmethod
    def get_active_loan(self, user_id: str, book_id: str) -> Optional[Loan]:
        pass

    @abstractmethod
    def count_active_loans(self, user_id: str) -> int:
        pass

    @abstractmethod
    def update(self, loan: Loan) -> None:
        pass

    @abstractmethod
    def get_oldest_reservation(self, book_id: str) -> Optional[Reservation]:
        pass