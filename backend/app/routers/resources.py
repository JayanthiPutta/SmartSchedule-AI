"""Generic CRUD for academic data. Reads: any signed-in user. Writes: admin only."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..auth import get_current_user, require_admin
from ..database import get_db
from .. import models, schemas

router = APIRouter()


def as_dict(row):
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def make_crud(model, schema_in, prefix):
    r = APIRouter(prefix=prefix, tags=[prefix.strip("/")])

    @r.get("")
    def list_items(db: Session = Depends(get_db), _=Depends(get_current_user)):
        return [as_dict(x) for x in db.scalars(select(model).order_by(model.id))]

    @r.post("", status_code=201)
    def create_item(body: schema_in, db: Session = Depends(get_db), _=Depends(require_admin)):
        item = model(**body.model_dump())
        db.add(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "That entry already exists or refers to something that does not exist.")
        return as_dict(item)

    @r.put("/{item_id}")
    def update_item(item_id: int, body: schema_in, db: Session = Depends(get_db), _=Depends(require_admin)):
        item = db.get(model, item_id)
        if not item:
            raise HTTPException(404, "Not found.")
        for k, v in body.model_dump().items():
            setattr(item, k, v)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "That change conflicts with an existing entry.")
        return as_dict(item)

    @r.delete("/{item_id}", status_code=204)
    def delete_item(item_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
        item = db.get(model, item_id)
        if not item:
            raise HTTPException(404, "Not found.")
        db.delete(item)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This item is still used by other records. Remove those first.")

    return r


for _model, _schema, _prefix in [
    (models.Department, schemas.DepartmentIn, "/departments"),
    (models.Faculty, schemas.FacultyIn, "/faculty"),
    (models.Section, schemas.SectionIn, "/sections"),
    (models.Room, schemas.RoomIn, "/rooms"),
    (models.Subject, schemas.SubjectIn, "/subjects"),
    (models.Assignment, schemas.AssignmentIn, "/assignments"),
    (models.ElectiveGroup, schemas.ElectiveGroupIn, "/elective-groups"),
    (models.ElectiveOption, schemas.ElectiveOptionIn, "/elective-options"),
]:
    router.include_router(make_crud(_model, _schema, _prefix))


def get_settings(db: Session) -> models.Setting:
    s = db.get(models.Setting, 1)
    if not s:
        s = models.Setting(id=1)
        db.add(s)
        db.commit()
    return s


@router.get("/settings", tags=["settings"])
def read_settings(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return as_dict(get_settings(db))


@router.put("/settings", tags=["settings"])
def write_settings(body: schemas.SettingsIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    if body.break_after >= body.periods_per_day:
        raise HTTPException(422, "Lunch must come before the last period.")
    s = get_settings(db)
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return as_dict(s)
