from pydantic import BaseModel, EmailStr, Field
from datetime import datetime

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(min_length=6)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserOut(BaseModel):
    id: str
    name: str
    email: str
    role: str
    created_at: datetime
    suspended: bool = False

class UserUpdateRole(BaseModel):
    role: str  # MEMBER, LIBRARIAN, ADMIN

class UserUpdateMaxBorrows(BaseModel):
    max_borrows: int = Field(gt=0)

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=6)