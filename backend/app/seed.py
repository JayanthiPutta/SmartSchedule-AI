"""
Loads the college's data (app/college_data.json, taken from the IV CSE Excel timetable) into an EMPTY database.

  python -m app.seed            load it if the database is new (this also happens automatically on first start)
  python -m app.seed --reset    wipe all academic data and load it again (user accounts other than admin are removed)
"""
import json
import sys
from pathlib import Path
from sqlalchemy import delete, select
from .database import Base, SessionLocal, engine
from . import models as m

DATA_FILE = Path(__file__).with_name("college_data.json")
WIPE_ORDER = [m.TimetableEntry, m.ElectiveOption, m.ElectiveGroup, m.Assignment, m.Section, m.Subject,
              m.Faculty, m.Room, m.Department, m.GenerationRun, m.Setting]


def is_first_run(db) -> bool:
    return db.get(m.Setting, 1) is None


def wipe(db):
    db.execute(delete(m.User).where(m.User.role != "admin"))
    for model in WIPE_ORDER:
        db.execute(delete(model))
    db.commit()


def load_college_data(db):
    d = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    db.add(m.Setting(id=1, **d["settings"]))
    dept = m.Department(**d["department"])
    db.add(dept)
    db.flush()
    rooms = {r["name"]: m.Room(**r) for r in d["rooms"]}
    faculty = {f["name"]: m.Faculty(department_id=dept.id, **f) for f in d["faculty"]}
    subjects = {s["code"]: m.Subject(department_id=dept.id, **s) for s in d["subjects"]}
    db.add_all(list(rooms.values()) + list(faculty.values()) + list(subjects.values()))
    db.flush()
    sections = {}
    for s in d["sections"]:
        sections[s["name"]] = m.Section(
            name=s["name"], department_id=dept.id, year=s["year"], strength=s["strength"],
            class_teacher_id=faculty[s["class_teacher"]].id if s.get("class_teacher") else None,
            home_room_id=rooms[s["classroom"]].id if s.get("classroom") else None)
    db.add_all(sections.values())
    db.flush()
    for a in d["assignments"]:
        db.add(m.Assignment(subject_id=subjects[a["subject"]].id, section_id=sections[a["section"]].id,
                            faculty_id=faculty[a["faculty"]].id if a.get("faculty") else None))
    for g in d["electives"]:
        group = m.ElectiveGroup(name=g["name"], hours_per_week=g["hours_per_week"],
                                section_ids=[sections[x].id for x in g["sections"]])
        db.add(group)
        db.flush()
        for o in g["options"]:
            db.add(m.ElectiveOption(group_id=group.id, subject_id=subjects[o["subject"]].id,
                                    faculty_id=faculty[o["faculty"]].id,
                                    section_ids=[sections[x].id for x in o.get("sections", [])],
                                    strength=o.get("strength")))
    db.commit()


def run(reset=False):
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        if reset:
            wipe(db)
        if is_first_run(db):
            load_college_data(db)
            print("Loaded the IV CSE data: 19 faculty, 4 sections, 13 subjects, 4 electives, 4 classrooms.")
        else:
            print("The database already has data; nothing loaded. Use  python -m app.seed --reset  to start over.")


if __name__ == "__main__":
    run(reset="--reset" in sys.argv)
