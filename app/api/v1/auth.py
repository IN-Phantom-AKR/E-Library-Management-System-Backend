from fastapi import APIRouter, Request
from pydantic import BaseModel, EmailStr
from app.schemas import UserCreate, UserLogin
from app.services.auth_service import register_user, login_user, forgot_password, reset_password
from app.services.event_service import log_event
from app.core.security import refresh_access_token

router = APIRouter(prefix="/auth", tags=["Auth"])

class RefreshRequest(BaseModel):
    refresh_token: str

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str

@router.post("/register")
def register(request: Request, user_data: UserCreate):
    result = register_user(user_data.name, user_data.email, user_data.password)
    log_event(
        user_id=result["user"]["id"],
        action="REGISTER",
        resource_type="USER",
        resource_id=result["user"]["id"],
        details={"email": user_data.email},
        ip=request.client.host if request.client else None
    )
    return result

@router.post("/login")
def login(request: Request, creds: UserLogin):
    result = login_user(creds.email, creds.password)
    log_event(
        user_id=result["user"]["id"],
        action="LOGIN",
        resource_type="USER",
        resource_id=result["user"]["id"],
        details={"email": creds.email},
        ip=request.client.host if request.client else None
    )
    return result

@router.post("/refresh")
def refresh_token(req: RefreshRequest):
    return refresh_access_token(req.refresh_token)

@router.post("/forgot-password")
def forgot(request: Request, req: ForgotPasswordRequest):
    return forgot_password(req.email)

@router.post("/reset-password")
def reset(req: ResetPasswordRequest):
    return reset_password(req.token, req.new_password)