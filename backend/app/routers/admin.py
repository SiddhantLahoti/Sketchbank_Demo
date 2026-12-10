# backend/app/routers/admin.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional

from ..database.database import get_db
from ..database import models
from ..security import hash_password, require_admin

router = APIRouter(
    prefix="/api/admin",
    tags=["Admin: User Management"],
    dependencies=[Depends(require_admin)],
)


class CreateUserRequest(BaseModel):
    username: str
    password: str
    role_id: int


class ResetPasswordRequest(BaseModel):
    new_password: str


class ToggleStatusRequest(BaseModel):
    is_active: bool


@router.get("/roles")
def list_roles(db: Session = Depends(get_db)):
    roles = db.query(models.Role).order_by(models.Role.id.asc()).all()
    return [{"id": r.id, "role_name": r.role_name} for r in roles]


@router.get("/users")
def list_users(db: Session = Depends(get_db)):
    users = db.query(models.User).order_by(models.User.id.asc()).all()
    return [
        {
            "id": u.id,
            "username": u.username,
            "role_id": u.role_id,
            "role_name": u.role.role_name if u.role else "Designer",
            "is_active": u.is_active,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        }
        for u in users
    ]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: CreateUserRequest,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    clean_username = payload.username.strip()

    if not clean_username:
        raise HTTPException(status_code=400, detail="Username cannot be empty.")
    if len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Password must be at least 4 characters.")

    if db.query(models.User).filter(models.User.username == clean_username).first():
        raise HTTPException(status_code=400, detail="Username already exists.")

    role = db.query(models.Role).filter(models.Role.id == payload.role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Selected role does not exist.")

    new_user = models.User(
        username=clean_username,
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(new_user)
    db.flush()

    db.add(
        models.AuditLog(
            user_id=admin_user.id,
            username=admin_user.username,
            action="ADMIN_CREATE_USER",
            details=f"Created user '{clean_username}' with role '{role.role_name}'",
        )
    )
    db.commit()
    db.refresh(new_user)

    return {
        "message": "User created successfully",
        "user": {
            "id": new_user.id,
            "username": new_user.username,
            "role_id": new_user.role_id,
            "role_name": role.role_name,
            "is_active": new_user.is_active,
            "created_at": new_user.created_at.isoformat() if new_user.created_at else None,
        },
    }


@router.put("/users/{user_id}/password")
def change_user_password(
    user_id: int,
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    if len(payload.new_password) < 4:
        raise HTTPException(status_code=400, detail="New password must be at least 4 characters.")

    target_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")

    target_user.hashed_password = hash_password(payload.new_password)

    db.add(
        models.AuditLog(
            user_id=admin_user.id,
            username=admin_user.username,
            action="ADMIN_RESET_PASSWORD",
            details=f"Changed password for user '{target_user.username}'",
        )
    )
    db.commit()
    return {"message": f"Password updated for '{target_user.username}'."}


@router.patch("/users/{user_id}/status")
def toggle_user_status(
    user_id: int,
    payload: ToggleStatusRequest,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    if user_id == admin_user.id:
        raise HTTPException(status_code=400, detail="You cannot suspend your own account.")

    target_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")

    target_user.is_active = payload.is_active
    status_label = "activated" if payload.is_active else "suspended"

    db.add(
        models.AuditLog(
            user_id=admin_user.id,
            username=admin_user.username,
            action="ADMIN_TOGGLE_USER_STATUS",
            details=f"User '{target_user.username}' {status_label}",
        )
    )
    db.commit()
    return {
        "message": f"User '{target_user.username}' {status_label}.",
        "is_active": target_user.is_active,
    }


@router.delete("/users/{user_id}")
def delete_user(
    user_id: int,
    db: Session = Depends(get_db),
    admin_user: models.User = Depends(require_admin),
):
    if user_id == admin_user.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own account.")

    target_user = db.query(models.User).filter(models.User.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")

    deleted_username = target_user.username

    # Preserve historical uploads, crops, attachments, and logs by detaching foreign keys
    db.query(models.UploadedPDF).filter_by(uploaded_by_user_id=user_id).update({"uploaded_by_user_id": None})
    db.query(models.CroppedProduct).filter_by(created_by_user_id=user_id).update({"created_by_user_id": None})
    db.query(models.ProductAttachment).filter_by(uploaded_by_user_id=user_id).update({"uploaded_by_user_id": None})
    db.query(models.AuditLog).filter_by(user_id=user_id).update({"user_id": None})

    db.delete(target_user)
    db.add(
        models.AuditLog(
            user_id=admin_user.id,
            username=admin_user.username,
            action="ADMIN_DELETE_USER",
            details=f"Deleted user '{deleted_username}'",
        )
    )
    db.commit()
    return {"message": f"User '{deleted_username}' deleted."}