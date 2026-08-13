from pydantic import BaseModel
from datetime import datetime

class ReservationCreate(BaseModel):
    book_id: str

class ReservationOut(BaseModel):
    id: str
    book_id: str
    status: str
    created_at: datetime
