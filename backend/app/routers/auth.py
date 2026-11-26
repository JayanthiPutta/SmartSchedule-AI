from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..auth import (create_token, get_current_user, hash_password, require_admin, user_dict, verify_password)
from ..database import get_db
from ..models import User
from ..schemas import LoginIn, UserIn

router = APIRouter(prefix="/auth", tags=["auth"])
users_router = APIRouter(prefix="/users", tags=["users"])


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect username or password.")
    return {"token": create_token(user), "user": user_dict(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_dict(user)


@users_router.get("")
def list_users(db: Session = Depends(get_db), _=Depends(require_admin)):
    return [user_dict(u) for u in db.scalars(select(User).order_by(User.id))]


@users_router.post("", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "That username is already taken.")
    if body.role == "faculty" and not body.faculty_id:
        raise HTTPException(422, "Choose the faculty member this account belongs to.")
    if body.role == "student" and not body.section_id:
        raise HTTPException(422, "Choose the section this student belongs to.")
    # Only keep the link that belongs to the role (a faculty account is not tied to one section).
    faculty_id = body.faculty_id if body.role == "faculty" else None
    section_id = body.section_id if body.role == "student" else None
    u = User(username=body.username, password_hash=hash_password(body.password), full_name=body.full_name,
             role=body.role, faculty_id=faculty_id, section_id=section_id)
    db.add(u)
    db.commit()
    return user_dict(u)


@users_router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), admin=Depends(require_admin)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User not found.")
    if u.id == admin.id:
        raise HTTPException(400, "You cannot delete your own account.")
    db.delete(u)
    db.commit()
