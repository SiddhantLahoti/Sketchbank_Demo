# backend/app/routers/auth.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel

from ..database.database import get_db
from ..database import models
from ..security import verify_password, create_access_token, get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = (
        db.query(models.User)
        .filter(models.User.username == payload.username.strip())
        .first()
    )

    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended. Please contact an administrator.",
        )

    role_name = user.role.role_name if user.role else "Designer"
    access_token = create_access_token(
        data={
            "sub": str(user.id),
            "username": user.username,
            "role": role_name,
        }
    )

    return {
        "success": True,
        "access_token": access_token,
        "token_type": "bearer",
        "user_id": user.id,
        "username": user.username,
        "role": role_name,
    }


@router.get("/me")
def get_me(current_user: models.User = Depends(get_current_user)):
    role_name = current_user.role.role_name if current_user.role else "Designer"
    return {
        "user_id": current_user.id,
        "username": current_user.username,
        "role": role_name,
        "is_active": current_user.is_active,
    }