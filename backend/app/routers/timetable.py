import math
from collections import defaultdict
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..auth import get_current_user, require_admin
from ..database import get_db
from ..models import (Assignment, ElectiveGroup, ElectiveOption, Faculty, GenerationRun, Room, Section, Subject,
                      TimetableEntry, User)
from ..pdf import timetable_pdf
from ..schemas import GenerateIn, MoveIn, SwapIn, TeacherIn
from ..solver import solve
from .resources import get_settings

router = APIRouter(prefix="/timetable", tags=["timetable"])
analytics_router = APIRouter(tags=["analytics"])


# ---------- reading the timetable ----------
def all_entries(db):
    """Every stored period as a flat dict. Regular classes and elective options share one shape."""
    secs = {s.id: s for s in db.scalars(select(Section))}
    out = []
    regular = db.execute(
        select(TimetableEntry, Assignment, Subject, Faculty, Room)
        .join(Assignment, TimetableEntry.assignment_id == Assignment.id)
        .join(Subject, Assignment.subject_id == Subject.id)
        .outerjoin(Faculty, Assignment.faculty_id == Faculty.id)
        .join(Room, TimetableEntry.room_id == Room.id)).all()
    for e, a, s, f, r in regular:
        sec = secs.get(a.section_id)
        out.append({"id": e.id, "day": e.day, "period": e.period, "block_id": e.block_id,
                    "assignment_id": a.id, "option_id": None, "subject": s.name, "subject_code": s.code,
                    "subject_type": s.subject_type, "faculty_id": f.id if f else None, "faculty": f.name if f else "",
                    "section_id": a.section_id, "section": sec.name if sec else "?", "section_ids": [a.section_id],
                    "occupies": [a.section_id], "room_id": r.id, "room": r.name, "is_elective": False, "group_id": None, "group_name": None})
    elective = db.execute(
        select(TimetableEntry, ElectiveOption, ElectiveGroup, Subject, Faculty, Room)
        .join(ElectiveOption, TimetableEntry.option_id == ElectiveOption.id)
        .join(ElectiveGroup, ElectiveOption.group_id == ElectiveGroup.id)
        .join(Subject, ElectiveOption.subject_id == Subject.id)
        .join(Faculty, ElectiveOption.faculty_id == Faculty.id)
        .join(Room, TimetableEntry.room_id == Room.id)).all()
    for e, o, g, s, f, r in elective:
        occupies = list(g.section_ids or [])
        ids = list(o.section_ids or []) or occupies          # the sections whose students sit in this class
        out.append({"id": e.id, "day": e.day, "period": e.period, "block_id": None,
                    "assignment_id": None, "option_id": o.id, "subject": s.name, "subject_code": s.code,
                    "subject_type": "theory", "faculty_id": f.id, "faculty": f.name,
                    "section_id": None, "section": " + ".join(secs[i].name for i in ids if i in secs),
                    "section_ids": ids, "occupies": occupies, "room_id": r.id, "room": r.name,
                    "is_elective": True, "group_id": g.id, "group_name": g.name})
    out.sort(key=lambda x: (x["day"], x["period"], x["id"]))
    return out


def fetch_entries(db, section_id=None, faculty_id=None, room_id=None, q=None):
    rows = all_entries(db)
    if section_id:
        rows = [e for e in rows if section_id in e["section_ids"]]
    if faculty_id:
        rows = [e for e in rows if e["faculty_id"] == faculty_id]
    if room_id:
        rows = [e for e in rows if e["room_id"] == room_id]
    if q:
        t = q.lower()
        keys = ("subject", "subject_code", "faculty", "section", "room", "group_name")
        rows = [e for e in rows if any(e[k] and t in e[k].lower() for k in keys)]
    return rows


def scope_filters(user: User, section_id, faculty_id, room_id):
    """Students see only their section; faculty see their own load unless browsing a section/room."""
    if user.role == "student":
        return user.section_id, None, None
    if user.role == "faculty":
        if faculty_id and faculty_id != user.faculty_id:
            raise HTTPException(403, "You can only view your own teaching schedule.")
        if not (section_id or room_id):
            return None, user.faculty_id, None
    return section_id, faculty_id, room_id


def find_conflicts(entries):
    """Number of double-bookings of faculty, rooms and sections (an elective group counts once per section)."""
    fac, room, sec = defaultdict(int), defaultdict(int), defaultdict(set)
    for e in entries:
        slot = (e["day"], e["period"])
        if e["faculty_id"] is not None:
            fac[(e["faculty_id"],) + slot] += 1
        room[(e["room_id"],) + slot] += 1
        who = ("g", e["group_id"]) if e["is_elective"] else ("e", e["id"])
        for s in e["occupies"]:
            sec[(s,) + slot].add(who)
    return (sum(c - 1 for c in fac.values() if c > 1) + sum(c - 1 for c in room.values() if c > 1)
            + sum(len(v) - 1 for v in sec.values() if len(v) > 1))


# ---------- generating ----------
def collect_input(db, ids, room_plan):
    """Build solver input for the chosen sections. Everything else in the timetable stays and is treated as busy.

    room_plan: {section_id: classroom_id or None}. None means 'choose a classroom automatically'.
    """
    st = get_settings(db)
    all_secs = {s.id: s for s in db.scalars(select(Section).order_by(Section.id))}
    problems, groups = [], []
    for g in db.scalars(select(ElectiveGroup)):
        gs = set(g.section_ids or [])
        if not gs & ids:
            continue
        if not gs <= ids:
            missing = ", ".join(all_secs[i].name for i in sorted(gs - ids) if i in all_secs)
            problems.append(f"Elective '{g.name}' is shared with {missing}. Include those sections in this run too "
                            f"so the elective can be scheduled for everyone at the same time.")
        elif not g.options:
            problems.append(f"Elective '{g.name}' has no teaching groups yet. Add them under Academic data > Elective classes.")
        else:
            groups.append(g)
    group_ids = {g.id for g in groups}

    existing = all_entries(db)
    replaced = [e for e in existing if (not e["is_elective"] and e["section_id"] in ids)
                or (e["is_elective"] and e["group_id"] in group_ids)]
    replaced_ids = {e["id"] for e in replaced}
    kept = [e for e in existing if e["id"] not in replaced_ids]
    base = defaultdict(int)
    for e in kept:
        if e["faculty_id"] is not None:
            base[e["faculty_id"]] += 1

    rows = db.execute(select(Assignment, Subject).join(Subject, Assignment.subject_id == Subject.id)
                      .where(Assignment.section_id.in_(ids))).all()
    data = {
        "days": st.days_per_week, "periods": st.periods_per_day, "break_after": st.break_after,
        "faculty": [{"id": f.id, "name": f.name, "max_hours": f.max_hours, "unavailable": f.unavailable or []}
                    for f in db.scalars(select(Faculty))],
        "sections": [{"id": s.id, "name": s.name, "strength": s.strength,
                      "room_id": room_plan[s.id] if s.id in room_plan else s.home_room_id}
                     for s in all_secs.values() if s.id in ids],
        "rooms": [{"id": r.id, "name": r.name, "capacity": r.capacity, "type": r.room_type}
                  for r in db.scalars(select(Room))],
        "assignments": [{"id": a.id, "subject_name": s.name, "subject_type": s.subject_type, "hours": s.hours_per_week,
                         "block_hours": s.block_hours, "section_id": a.section_id, "faculty_id": a.faculty_id}
                        for a, s in rows],
        "electives": [{"id": g.id, "name": g.name, "hours": g.hours_per_week, "section_ids": list(g.section_ids),
                       "options": [{"id": o.id, "subject_name": db.get(Subject, o.subject_id).name,
                                    "faculty_id": o.faculty_id, "section_ids": list(o.section_ids or []),
                                    "strength": o.strength} for o in g.options]}
                      for g in groups],
        "busy": {"faculty": [[e["faculty_id"], e["day"], e["period"]] for e in kept if e["faculty_id"] is not None],
                 "rooms": [[e["room_id"], e["day"], e["period"]] for e in kept]},
        "base_hours": dict(base),
    }
    return data, problems, replaced_ids


@router.post("/generate")
def generate(body: GenerateIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    sections = {s.id: s for s in db.scalars(select(Section))}
    ids = (set(body.section_ids) if body.section_ids else set(sections)) & set(sections)
    if not ids:
        raise HTTPException(422, "Choose at least one section to generate for.")
    scope = [sections[i].name for i in sorted(ids)]
    plan = {sid: rid for sid, rid in body.room_plan.items() if sid in ids}
    data, problems, replaced_ids = collect_input(db, ids, plan)
    empty = {"sessions": 0, "wall_time": 0.0, "objective": None}
    if problems:
        return {"success": False, "status": "INVALID_INPUT", "problems": problems, "scope": scope,
                "stats": empty, "entries_created": 0, "classrooms": {}}
    if not data["assignments"] and not data["electives"]:
        raise HTTPException(422, "The chosen sections have no teaching assignments or electives yet.")
    result = solve(data, time_limit=body.time_limit)
    run = GenerationRun(status=result["status"], objective=result["stats"]["objective"],
                        wall_time=result["stats"]["wall_time"], sessions=result["stats"]["sessions"],
                        message=" ".join(result["problems"]))
    db.add(run)
    if result["success"]:
        if replaced_ids:
            db.query(TimetableEntry).filter(TimetableEntry.id.in_(replaced_ids)).delete(synchronize_session=False)
        db.add_all([TimetableEntry(**e) for e in result["entries"]])
        db.flush()
        if find_conflicts(all_entries(db)):          # safety net: never save a timetable with a double booking
            db.rollback()
            db.add(GenerationRun(status="REJECTED", message="A double booking was detected, so nothing was saved."))
            db.commit()
            return {"success": False, "status": "REJECTED", "scope": scope, "stats": result["stats"],
                    "entries_created": 0, "classrooms": {},
                    "problems": ["The generated timetable contained a double booking, so it was not saved. Please report this."]}
        for sid, rid in plan.items():                # remember the classroom plan for next time
            sections[sid].home_room_id = rid
    db.commit()
    names = {r.id: r.name for r in db.scalars(select(Room))}
    return {"success": result["success"], "status": result["status"], "problems": result["problems"], "scope": scope,
            "stats": result["stats"], "entries_created": len(result["entries"]),
            "classrooms": {sections[sid].name: names.get(rid, "") for sid, rid in result["section_rooms"].items()}}


# ---------- viewing ----------
@router.get("")
def list_timetable(section_id: int | None = None, faculty_id: int | None = None, room_id: int | None = None,
                   q: str | None = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    section_id, faculty_id, room_id = scope_filters(user, section_id, faculty_id, room_id)
    return fetch_entries(db, section_id, faculty_id, room_id, q)


ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}


def section_page(db, sec, entries):
    """One PDF page laid out like the college's Excel timetable."""
    mine = [e for e in entries if sec.id in e["section_ids"]]
    room_name = ""
    if sec.home_room_id and db.get(Room, sec.home_room_id):
        room_name = db.get(Room, sec.home_room_id).name
    else:
        regular = [e["room"] for e in mine if not e["is_elective"]]
        room_name = max(set(regular), key=regular.count) if regular else ""
    ct = db.get(Faculty, sec.class_teacher_id) if sec.class_teacher_id else None
    teacher = ct.name if ct else ""
    seen, legend = set(), []
    for e in mine:
        if e["faculty"] and (e["subject_code"], e["faculty"]) not in seen:
            seen.add((e["subject_code"], e["faculty"]))
            legend.append(f"{e['subject_code']}: {e['faculty']}")
    return {"kind": "section", "entries": mine, "legend": "   |   ".join(legend),
            "left": ([f"Class Teacher: {teacher}"] if teacher else []),
            "heading": f"{ROMAN.get(sec.year, sec.year)} {sec.name}   -   Room: {room_name}"}


def pdf_response(pages, st):
    pdf = timetable_pdf(pages, st)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="timetable.pdf"'})


@router.get("/pdf")
def export_pdf(section_id: int | None = None, faculty_id: int | None = None, room_id: int | None = None,
               db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    section_id, faculty_id, room_id = scope_filters(user, section_id, faculty_id, room_id)
    entries = fetch_entries(db, section_id, faculty_id, room_id)
    st = get_settings(db)
    if section_id:
        page = section_page(db, db.get(Section, section_id), entries)
    elif faculty_id:
        page = {"kind": "faculty", "entries": entries, "legend": "", "left": [],
                "heading": f"Teaching timetable: {db.get(Faculty, faculty_id).name}"}
    elif room_id:
        page = {"kind": "room", "entries": entries, "legend": "", "left": [],
                "heading": f"Room timetable: {db.get(Room, room_id).name}"}
    else:
        raise HTTPException(422, "Choose a section, faculty member or room to export.")
    return pdf_response([page], st)


@router.get("/pdf-all")
def export_pdf_all(year: int | None = None, section_ids: str | None = None,
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """One PDF with a page for every section (like the Excel sheet), optionally for one year only."""
    if user.role == "student":
        raise HTTPException(403, "Students can download their own section's timetable only.")
    secs = list(db.scalars(select(Section).order_by(Section.year, Section.name)))
    if year:
        secs = [s for s in secs if s.year == year]
    if section_ids:
        wanted = {int(x) for x in section_ids.split(",") if x.strip().isdigit()}
        secs = [s for s in secs if s.id in wanted]
    if not secs:
        raise HTTPException(422, "No sections to export.")
    entries = all_entries(db)
    return pdf_response([section_page(db, s, entries) for s in secs], get_settings(db))


# ---------- editing ----------
def unit_of(entries, e):
    """The periods that always move together: a lab block, or all options of one elective period."""
    if e["is_elective"]:
        unit = [x for x in entries if x["is_elective"] and x["group_id"] == e["group_id"]
                and x["day"] == e["day"] and x["period"] == e["period"]]
    elif e["block_id"]:
        unit = [x for x in entries if x["block_id"] == e["block_id"]]
    else:
        unit = [e]
    return sorted(unit, key=lambda x: (x["period"], x["id"]))


def clash_between(e, room_id, o):
    if e["faculty_id"] is not None and o["faculty_id"] == e["faculty_id"]:
        return f"{o['faculty']} already teaches {o['subject_code']} then."
    same_group = e["is_elective"] and o["is_elective"] and e["group_id"] == o["group_id"]
    if set(o["occupies"]) & set(e["occupies"]) and not same_group:
        return f"{o['section']} already has {o['subject_code']} then."
    if o["room_id"] == room_id:
        return f"{o['room']} is already in use then."
    return None


def check_moves(db, moves, entries):
    """moves: [{entry, day, period, room_id}]. Returns an error message, or None when everything fits."""
    for m in moves:
        f = db.get(Faculty, m["entry"]["faculty_id"]) if m["entry"]["faculty_id"] is not None else None
        if f and [m["day"], m["period"]] in [list(u) for u in (f.unavailable or [])]:
            return f"{f.name} is unavailable at that time."
    moving = {m["entry"]["id"] for m in moves}
    for m in moves:
        for o in entries:
            if o["id"] in moving or o["day"] != m["day"] or o["period"] != m["period"]:
                continue
            msg = clash_between(m["entry"], m["room_id"], o)
            if msg:
                return msg
    for i, a in enumerate(moves):
        for b in moves[i + 1:]:
            if (a["day"], a["period"]) == (b["day"], b["period"]):
                msg = clash_between(a["entry"], a["room_id"], {**b["entry"], "room_id": b["room_id"]})
                if msg:
                    return msg
    return None


def needed_capacity(db, e):
    """Seats a class needs. Elective classes use their stated student count (none stated = any room)."""
    if e["is_elective"]:
        return db.get(ElectiveOption, e["option_id"]).strength or 0
    return db.get(Section, e["section_id"]).strength


def save_moves(db, moves):
    for m in moves:
        row = db.get(TimetableEntry, m["entry"]["id"])
        row.day, row.period, row.room_id = m["day"], m["period"], m["room_id"]
    db.commit()


@router.put("/entries/{entry_id}")
def move_entry(entry_id: int, body: MoveIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    """Move a class to another day/period/room. Lab blocks and elective periods move as one unit."""
    st = get_settings(db)
    entries = all_entries(db)
    e0 = next((e for e in entries if e["id"] == entry_id), None)
    if not e0:
        raise HTTPException(404, "Class not found.")
    unit = unit_of(entries, e0)
    offset = body.period - e0["period"]
    new_periods = [e["period"] + offset for e in unit]
    if not 0 <= body.day < st.days_per_week or min(new_periods) < 0 or max(new_periods) >= st.periods_per_day:
        raise HTTPException(422, "That slot is outside the timetable.")
    if st.break_after and min(new_periods) < st.break_after <= max(new_periods):
        raise HTTPException(422, "A multi-period class cannot run across the lunch break.")
    room = db.get(Room, body.room_id)
    if not room:
        raise HTTPException(404, "Room not found.")
    if room.room_type != ("lab" if e0["subject_type"] == "lab" else "theory"):
        raise HTTPException(422, f"{e0['subject']} needs a {e0['subject_type']} room.")
    if room.capacity < needed_capacity(db, e0):
        raise HTTPException(422, f"{room.name} seats {room.capacity}, which is too small for this class.")
    moves = [{"entry": e, "day": body.day, "period": p,
              "room_id": room.id if (not e0["is_elective"] or e["id"] == e0["id"]) else e["room_id"]}
             for e, p in zip(unit, new_periods)]
    err = check_moves(db, moves, entries)
    if err:
        raise HTTPException(409, err)
    save_moves(db, moves)
    return {"ok": True}


@router.post("/swap")
def swap_entries(body: SwapIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    """Exchange the time slots of two classes (rooms stay with their class)."""
    entries = all_entries(db)
    a = next((e for e in entries if e["id"] == body.entry_a), None)
    b = next((e for e in entries if e["id"] == body.entry_b), None)
    if not a or not b:
        raise HTTPException(404, "Class not found.")
    ua, ub = unit_of(entries, a), unit_of(entries, b)
    if {e["id"] for e in ua} & {e["id"] for e in ub}:
        raise HTTPException(422, "Pick two different classes to swap.")
    sa = sorted({(e["day"], e["period"]) for e in ua})
    sb = sorted({(e["day"], e["period"]) for e in ub})
    if len(sa) != len(sb):
        raise HTTPException(422, "These classes have different lengths (for example a lab block and a single period), so they cannot be swapped.")
    moves = []
    for unit, src, dst in ((ua, sa, sb), (ub, sb, sa)):
        for e in unit:
            d, p = dst[src.index((e["day"], e["period"]))]
            moves.append({"entry": e, "day": d, "period": p, "room_id": e["room_id"]})
    err = check_moves(db, moves, entries)
    if err:
        raise HTTPException(409, err)
    save_moves(db, moves)
    return {"ok": True}


@router.put("/entries/{entry_id}/teacher")
def change_teacher(entry_id: int, body: TeacherIn, db: Session = Depends(get_db), _=Depends(require_admin)):
    """Give a subject (for that section, or that elective option) to another teacher for every one of its periods."""
    entries = all_entries(db)
    e0 = next((e for e in entries if e["id"] == entry_id), None)
    if not e0:
        raise HTTPException(404, "Class not found.")
    fac = db.get(Faculty, body.faculty_id)
    if not fac:
        raise HTTPException(404, "Teacher not found.")
    key = "option_id" if e0["is_elective"] else "assignment_id"
    targets = [e for e in entries if e[key] == e0[key]]
    ids = {e["id"] for e in targets}
    blocked = [list(u) for u in (fac.unavailable or [])]
    for t in targets:
        if [t["day"], t["period"]] in blocked:
            raise HTTPException(409, f"{fac.name} is unavailable on one of this subject's periods.")
        for o in entries:
            if o["id"] not in ids and o["faculty_id"] == fac.id and (o["day"], o["period"]) == (t["day"], t["period"]):
                raise HTTPException(409, f"{fac.name} already teaches {o['subject_code']} at one of those times.")
    current = sum(1 for e in entries if e["faculty_id"] == fac.id and e["id"] not in ids)
    if current + len(targets) > fac.max_hours:
        raise HTTPException(409, f"{fac.name} would exceed the weekly limit of {fac.max_hours} hours.")
    if e0["is_elective"]:
        db.get(ElectiveOption, e0["option_id"]).faculty_id = fac.id
    else:
        db.get(Assignment, e0["assignment_id"]).faculty_id = fac.id
    db.commit()
    return {"ok": True}


@router.delete("/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: int, db: Session = Depends(get_db), _=Depends(require_admin)):
    entries = all_entries(db)
    e0 = next((e for e in entries if e["id"] == entry_id), None)
    if not e0:
        raise HTTPException(404, "Class not found.")
    for e in unit_of(entries, e0):
        db.delete(db.get(TimetableEntry, e["id"]))
    db.commit()


# ---------- analytics ----------
@analytics_router.get("/analytics")
def analytics(db: Session = Depends(get_db), _=Depends(require_admin)):
    st = get_settings(db)
    slots = st.days_per_week * st.periods_per_day
    entries = all_entries(db)
    fac_hours, room_hours = defaultdict(int), defaultdict(int)
    for e in entries:
        if e["faculty_id"] is not None:
            fac_hours[e["faculty_id"]] += 1
        room_hours[e["room_id"]] += 1
    required = sum(s.hours_per_week for _a, s in db.execute(
        select(Assignment, Subject).join(Subject, Assignment.subject_id == Subject.id)).all())
    required += sum(g.hours_per_week * len(g.options) for g in db.scalars(select(ElectiveGroup)))
    last = db.scalar(select(GenerationRun).order_by(GenerationRun.id.desc()))
    return {
        "counts": {"faculty": db.scalar(select(func.count(Faculty.id))), "sections": db.scalar(select(func.count(Section.id))),
                   "rooms": db.scalar(select(func.count(Room.id))), "subjects": db.scalar(select(func.count(Subject.id)))},
        "scheduled_periods": len(entries), "required_periods": required, "conflicts": find_conflicts(entries),
        "faculty_workload": [{"name": f.name, "hours": fac_hours[f.id], "max_hours": f.max_hours}
                             for f in db.scalars(select(Faculty).order_by(Faculty.name))],
        "room_utilization": [{"name": r.name, "type": r.room_type, "used": room_hours[r.id], "total": slots,
                              "percent": round(100 * room_hours[r.id] / slots)}
                             for r in db.scalars(select(Room).order_by(Room.name))],
        "last_run": None if not last else {"status": last.status, "wall_time": last.wall_time, "sessions": last.sessions,
                                           "objective": last.objective, "message": last.message,
                                           "created_at": last.created_at.isoformat()},
    }
