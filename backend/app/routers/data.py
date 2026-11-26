"""Backup and restore of all academic data as one JSON file (so a copy can be handed to someone else)."""
from datetime import datetime
from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session
from ..auth import hash_password, require_admin
from ..database import engine, get_db
from .. import models as m

router = APIRouter(prefix="/data", tags=["backup"])

# Parents before children, so rows can be inserted in this order and deleted in reverse.
ORDER = [m.Department, m.Faculty, m.Room, m.Setting, m.Section, m.Subject, m.Assignment, m.ElectiveGroup,
         m.ElectiveOption, m.TimetableEntry, m.User]


def rows_of(db, model):
    return [{c.name: getattr(r, c.name) for c in model.__table__.columns} for r in db.scalars(select(model))]


@router.get("/backup")
def backup(db: Session = Depends(get_db), _=Depends(require_admin)):
    return {"format": "smartschedule-backup", "version": 3, "created": datetime.utcnow().isoformat(),
            "tables": {model.__tablename__: rows_of(db, model) for model in ORDER}}


@router.post("/restore")
def restore(payload: dict = Body(...), db: Session = Depends(get_db), _=Depends(require_admin)):
    if payload.get("format") != "smartschedule-backup" or "tables" not in payload:
        raise HTTPException(422, "This is not a SmartSchedule backup file.")
    tables = payload["tables"]
    try:
        for model in reversed(ORDER):
            db.execute(delete(model))
        for model in ORDER:
            cols = {c.name for c in model.__table__.columns}
            rows = [{k: v for k, v in row.items() if k in cols} for row in tables.get(model.__tablename__, [])]
            if rows:
                db.execute(model.__table__.insert(), rows)
        if not db.scalar(select(m.User).where(m.User.role == "admin")):
            db.add(m.User(username="admin", full_name="Administrator", role="admin", password_hash=hash_password("admin123")))
        db.flush()
        if engine.dialect.name == "postgresql":
            for model in ORDER:
                t = model.__tablename__
                db.execute(text(f"SELECT setval(pg_get_serial_sequence('{t}', 'id'), COALESCE((SELECT MAX(id) FROM {t}), 0) + 1, false)"))
        db.commit()
    except Exception as exc:                     # a bad file must never leave the database half-restored
        db.rollback()
        raise HTTPException(422, f"The backup could not be restored ({type(exc).__name__}). Nothing was changed.")
    return {"ok": True, "counts": {k: len(v) for k, v in tables.items()}}
