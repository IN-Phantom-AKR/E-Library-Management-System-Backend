from pydantic import BaseModel, Field
from typing import Optional

class BookCreate(BaseModel):
    title: str
    author: str
    description: str
    genre: Optional[str] = None
    isbn: Optional[str] = None
    total_copies: int = Field(gt=0)

class BookUpdate(BaseModel):
    title: Optional[str] = None
    author: Optional[str] = None
    description: Optional[str] = None
    genre: Optional[str] = None
    isbn: Optional[str] = None

class BookOut(BaseModel):
    id: str
    title: str
    author: str
    genre: Optional[str]
    isbn: Optional[str]
    description: str
    total_copies: int
    available_copies: int
    ai_summary: Optional[str]
    average_rating: Optional[float] = None
    review_count: int = 0