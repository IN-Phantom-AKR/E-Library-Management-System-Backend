from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class BorrowRequest(BaseModel):
    book_id: str

class LoanOut(BaseModel):
    id: str
    book_id: str
    checkout_date: datetime
    due_date: datetime
    return_date: Optional[datetime]
    status: str
    fine_amount: float