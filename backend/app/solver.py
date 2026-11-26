"""
Timetable optimisation with Google OR-Tools CP-SAT.

The solver is independent of the database: it takes a plain dict and returns a plain dict.

Input (day/period numbers start at 0)
-----
{
  "days": 5, "periods": 6, "break_after": 3,
  "faculty":     [{"id", "name", "max_hours", "unavailable": [[day, period], ...]}],
  "sections":    [{"id", "name", "strength", "room_id": classroom id | None (None = choose automatically)}],
  "rooms":       [{"id", "name", "capacity", "type": "theory" | "lab"}],
  "assignments": [{"id", "subject_name", "subject_type", "hours", "block_hours": int | None,
                   "section_id", "faculty_id": id | None}],
  "electives":   [{"id", "name", "hours", "section_ids": [...],
                   "options": [{"id", "subject_name", "faculty_id", "section_ids": [...] | [], "strength": int | None}]}],
  "busy":        {"faculty": [[faculty_id, day, period], ...], "rooms": [[room_id, day, period], ...]},
  "base_hours":  {faculty_id: hours already taught in classes that are NOT being regenerated},
}

Hard constraints
  H1  every session is placed exactly once
  H2  a teacher teaches at most one class per period (across ALL years that are scheduled or already fixed)
  H3  a section attends at most one class per period
  H4  a room hosts at most one class per period
  H5  lab sessions use lab rooms, theory sessions use theory rooms
  H6  room capacity >= number of students
  H7  a multi-period session (lab) is consecutive, on ONE day, and never straddles the lunch break
  H8  teachers are never scheduled when unavailable or already busy elsewhere
  H9  a subject is repeated on one day at most once more than an even spread requires (labs: never)
  H10 a section's theory classes all happen in ONE classroom (chosen by you, or picked automatically)
  H11 an elective period occupies ALL its sections at the same time; every teaching group (option) runs in
      parallel in its own room, each with its own teacher

Soft goals (minimised)
  S1 idle gaps in a section's day         S2 uneven teacher load across days
  S3 slight preference for earlier periods
  S4 elective classes prefer the classrooms of the sections they serve
  S5 repeating a subject twice on one day
"""
import math
from collections import defaultdict

from ortools.sat.python import cp_model

W_GAP, W_FACULTY_PEAK, W_LATE, W_AWAY_ROOM, W_REPEAT = 10, 3, 1, 2, 8


def longest_stretch(P, B):
    """Longest run of periods that does not cross the lunch break."""
    return max(B, P - B) if 0 < B < P else P


def block_size(a, P, B):
    if a["subject_type"] != "lab":
        return 1
    return max(1, min(a.get("block_hours") or a["hours"], longest_stretch(P, B)))


def build_sessions(assignments, P, B):
    sessions = []
    for a in assignments:
        h, size = a["hours"], block_size(a, P, B)
        sizes = [size] * (h // size) + ([h % size] if h % size else [])
        for s in sizes:
            sessions.append({"sid": len(sessions), "a": a, "len": s})
    return sessions


def option_sections(group, option):
    return option.get("section_ids") or group["section_ids"]


def precheck(data):
    """Cheap feasibility checks that explain *why* a timetable is impossible, in plain words."""
    D, P, B = data["days"], data["periods"], data.get("break_after", 0)
    slots = D * P
    errors = []
    sec = {s["id"]: s for s in data["sections"]}
    fac = {f["id"]: f for f in data["faculty"]}
    rooms = data["rooms"]
    room_by_id = {r["id"]: r for r in rooms}
    theory_rooms = [r for r in rooms if r["type"] == "theory"]
    busy_fac = defaultdict(set)
    for f, d, p in data.get("busy", {}).get("faculty", []):
        busy_fac[f].add((d, p))
    fac_hours = defaultdict(int, {int(k): v for k, v in data.get("base_hours", {}).items()})
    sec_hours, type_hours = defaultdict(int), defaultdict(int)
    stretch = longest_stretch(P, B)

    for s in data["sections"]:
        rid = s.get("room_id")
        if rid:
            r = room_by_id.get(rid)
            if not r or r["type"] != "theory" or r["capacity"] < s["strength"]:
                errors.append(f"The classroom chosen for {s['name']} must be a theory room seating at least "
                              f"{s['strength']} students.")

    for a in data["assignments"]:
        if a.get("faculty_id"):
            fac_hours[a["faculty_id"]] += a["hours"]
        sec_hours[a["section_id"]] += a["hours"]
        type_hours[a["subject_type"]] += a["hours"]
        kind = "lab" if a["subject_type"] == "lab" else "theory"
        section = sec[a["section_id"]]
        if not any(r["type"] == kind and r["capacity"] >= section["strength"] for r in rooms):
            errors.append(f"No {kind} room can hold {section['name']} ({section['strength']} students) for {a['subject_name']}.")
        if kind == "lab" and (a.get("block_hours") or 0) > stretch:
            errors.append(f"{a['subject_name']} needs {a['block_hours']} periods in a row, but the longest stretch "
                          f"without the lunch break is {stretch} periods.")

    for g in data.get("electives", []):
        for sid in g["section_ids"]:
            sec_hours[sid] += g["hours"]
        if len(g["options"]) > len(theory_rooms):
            errors.append(f"Elective '{g['name']}' has {len(g['options'])} teaching groups running together but only "
                          f"{len(theory_rooms)} theory rooms exist.")
        teachers = [o["faculty_id"] for o in g["options"]]
        for t in set(teachers):
            if teachers.count(t) > 1:
                errors.append(f"{fac[t]['name']} is the teacher of more than one group of elective '{g['name']}'. "
                              f"One teacher cannot take two classes in the same period.")
        for o in g["options"]:
            fac_hours[o["faculty_id"]] += g["hours"]
            type_hours["theory"] += g["hours"]
            need = o.get("strength") or 0
            if need and not any(r["capacity"] >= need for r in theory_rooms):
                errors.append(f"No theory room can hold {need} students for {o['subject_name']} in elective '{g['name']}'.")

    for fid, h in fac_hours.items():
        if fid not in fac:
            continue
        f = fac[fid]
        free = slots - len({tuple(u) for u in f.get("unavailable", [])} | busy_fac[fid])
        if h > f["max_hours"]:
            errors.append(f"{f['name']} is given {h} periods a week but the limit is {f['max_hours']}. "
                          f"Raise the limit under Faculty or reassign a subject.")
        if h > free:
            errors.append(f"{f['name']} needs {h} periods but only {free} are free.")
    for sid, h in sec_hours.items():
        if h > slots:
            errors.append(f"Section {sec[sid]['name']} needs {h} periods a week but the week has only {slots}. "
                          f"Check that elective subjects are not also listed under Teaching assignments.")
    for kind in ("theory", "lab"):
        n_rooms = sum(1 for r in rooms if r["type"] == kind)
        if type_hours[kind] > n_rooms * slots:
            errors.append(f"Not enough {kind} rooms: {type_hours[kind]} room-periods needed, {n_rooms * slots} available.")
    return errors


def _fail(status, problems, n_sessions=0, wall=0.0):
    return {"success": False, "status": status, "entries": [], "problems": problems, "section_rooms": {},
            "stats": {"sessions": n_sessions, "wall_time": wall, "objective": None}}


def solve(data, time_limit=30.0, workers=8):
    D, P = data["days"], data["periods"]
    B = data.get("break_after", 0)

    errors = precheck(data)
    if errors:
        return _fail("INVALID_INPUT", errors)

    sec = {s["id"]: s for s in data["sections"]}
    rooms = data["rooms"]
    room_by_id = {r["id"]: r for r in rooms}
    theory_rooms = [r for r in rooms if r["type"] == "theory"]
    unavailable = {f["id"]: {tuple(u) for u in f.get("unavailable", [])} for f in data["faculty"]}
    busy = data.get("busy", {})
    busy_fac = {tuple(x) for x in busy.get("faculty", [])}
    busy_room = {tuple(x) for x in busy.get("rooms", [])}

    def fac_blocked(fid, d, p):
        return fid is not None and ((d, p) in unavailable.get(fid, ()) or (fid, d, p) in busy_fac)

    sessions = build_sessions(data["assignments"], P, B)
    electives = data.get("electives", [])

    model = cp_model.CpModel()
    obj = []
    placements = defaultdict(list)          # sid -> [(day, start, room_id, var)]
    fac_cells, sec_cells, room_cells = defaultdict(list), defaultdict(list), defaultdict(list)
    fac_day_load = defaultdict(list)        # (teacher, day) -> [(length, var)]
    asg_day = defaultdict(list)             # (assignment or ("g", group), day) -> [var]
    n_sessions = defaultdict(int)
    lab_assignments = {a["id"] for a in data["assignments"] if a["subject_type"] == "lab"}

    # ---- H10: each section's classroom (fixed by you, or chosen here) ----
    has_theory = {a["section_id"] for a in data["assignments"] if a["subject_type"] != "lab"}
    explicit = {s["id"]: s["room_id"] for s in data["sections"] if s.get("room_id")}
    auto = [s for s in data["sections"] if not s.get("room_id") and s["id"] in has_theory]
    exclusive = len(has_theory) <= len(theory_rooms)     # enough rooms for one classroom per section
    taken = set(explicit.values())
    class_var, auto_rooms = {}, {}
    for s in auto:
        cands = [r for r in theory_rooms if r["capacity"] >= s["strength"] and not (exclusive and r["id"] in taken)]
        if not cands:
            return _fail("INFEASIBLE", [f"No free classroom is big enough for {s['name']} ({s['strength']} students). "
                                        f"Add a room or choose classrooms by hand."])
        auto_rooms[s["id"]] = cands
        for r in cands:
            class_var[(s["id"], r["id"])] = model.NewBoolVar(f"class_{s['id']}_{r['id']}")
        model.AddExactlyOne(class_var[(s["id"], r["id"])] for r in cands)
    if exclusive:
        for r in theory_rooms:
            vs = [class_var[(s["id"], r["id"])] for s in auto if (s["id"], r["id"]) in class_var]
            if len(vs) > 1:
                model.AddAtMostOne(vs)

    # ---- regular classes ----
    for s in sessions:
        a, L, sid = s["a"], s["len"], s["sid"]
        fid = a.get("faculty_id")
        n_sessions[a["id"]] += 1
        section = sec[a["section_id"]]
        kind = "lab" if a["subject_type"] == "lab" else "theory"
        if kind == "lab":
            usable = [r for r in rooms if r["type"] == "lab" and r["capacity"] >= section["strength"]]
        elif section["id"] in explicit:
            usable = [room_by_id[explicit[section["id"]]]]
        else:
            usable = auto_rooms[section["id"]]
        for d in range(D):
            for p in range(P - L + 1):
                if B and p < B < p + L:                                          # H7
                    continue
                cells = [(d, p + k) for k in range(L)]
                if any(fac_blocked(fid, *c) for c in cells):                     # H8
                    continue
                for r in usable:
                    if any((r["id"],) + c in busy_room for c in cells):
                        continue
                    v = model.NewBoolVar(f"x_{sid}_{d}_{p}_{r['id']}")
                    placements[sid].append((d, p, r["id"], v))
                    obj.append(W_LATE * p * v)
                    if (section["id"], r["id"]) in class_var and kind == "theory":
                        model.AddImplication(v, class_var[(section["id"], r["id"])])
                    for c in cells:
                        sec_cells[(a["section_id"],) + c].append(v)
                        room_cells[(r["id"],) + c].append(v)
                        if fid is not None:
                            fac_cells[(fid,) + c].append(v)
                    if fid is not None:
                        fac_day_load[(fid, d)].append((L, v))
                    asg_day[(a["id"], d)].append(v)
        if not placements[sid]:
            return _fail("INFEASIBLE", [f"{a['subject_name']} (section {section['name']}) has no valid slot: check "
                                        f"teacher availability, room types and the classroom."], len(sessions))
        model.AddExactlyOne(v for *_, v in placements[sid])                       # H1

    # ---- elective periods ----
    elective_x = []                         # (option_id, day, period, room_id, var)
    elective_start = defaultdict(list)      # group id -> [slot-index expression per hour]
    for g in electives:
        opts = g["options"]
        n_sessions[("g", g["id"])] = g["hours"]
        needs = [o.get("strength") or 0 for o in opts]
        prefs = [{explicit[s] for s in option_sections(g, o) if s in explicit} for o in opts]
        for h in range(g["hours"]):
            ys = []
            for d in range(D):
                for p in range(P):
                    if any(fac_blocked(o["faculty_id"], d, p) for o in opts):
                        continue
                    per_opt = []
                    for need in needs:
                        rs = [r for r in theory_rooms if r["capacity"] >= need and (r["id"], d, p) not in busy_room]
                        if not rs:
                            break
                        per_opt.append(rs)
                    if len(per_opt) < len(opts):
                        continue
                    y = model.NewBoolVar(f"y_{g['id']}_{h}_{d}_{p}")
                    for k, (o, rs) in enumerate(zip(opts, per_opt)):
                        xs = []
                        for r in rs:
                            v = model.NewBoolVar(f"e_{g['id']}_{h}_{o['id']}_{d}_{p}_{r['id']}")
                            xs.append(v)
                            elective_x.append((o["id"], d, p, r["id"], v))
                            fac_cells[(o["faculty_id"], d, p)].append(v)
                            room_cells[(r["id"], d, p)].append(v)
                            fac_day_load[(o["faculty_id"], d)].append((1, v))
                            if prefs[k] and r["id"] not in prefs[k]:             # S4
                                obj.append(W_AWAY_ROOM * v)
                        model.Add(sum(xs) == y)                                  # one room per group, same slot
                    for sid_ in g["section_ids"]:
                        sec_cells[(sid_, d, p)].append(y)                        # H11
                    asg_day[(("g", g["id"]), d)].append(y)
                    obj.append(W_LATE * p * y)
                    ys.append((d, p, y))
            if not ys:
                return _fail("INFEASIBLE", [f"Elective '{g['name']}' has no period where all its teachers and enough "
                                            f"rooms are free together."], len(sessions))
            model.AddExactlyOne(y for *_, y in ys)
            elective_start[g["id"]].append(sum((d * P + p) * y for d, p, y in ys))

    for cells in (fac_cells, sec_cells, room_cells):                              # H2-H4
        for vs in cells.values():
            if len(vs) > 1:
                model.AddAtMostOne(vs)

    for (aid, _d), vs in asg_day.items():                                         # H9 / S5
        limit = math.ceil(n_sessions[aid] / D)
        cap = limit if aid in lab_assignments else limit + 1
        if len(vs) > cap:
            model.Add(sum(vs) <= cap)
        if cap > limit and len(vs) > limit:
            extra = model.NewBoolVar(f"rep_{aid}_{_d}")
            model.Add(sum(vs) - limit <= extra)
            obj.append(W_REPEAT * extra)

    # Symmetry breaking: identical sessions of one assignment / elective go in increasing slot order.
    start_idx, groups = {}, defaultdict(list)
    for s in sessions:
        start_idx[s["sid"]] = sum((d * P + p) * v for d, p, _r, v in placements[s["sid"]])
        groups[(s["a"]["id"], s["len"])].append(s["sid"])
    for sids in groups.values():
        for s1, s2 in zip(sids, sids[1:]):
            model.Add(start_idx[s1] < start_idx[s2])
    for exprs in elective_start.values():
        for e1, e2 in zip(exprs, exprs[1:]):
            model.Add(e1 < e2)

    for f in data["faculty"]:                                                     # S2
        loads = [(d, fac_day_load.get((f["id"], d))) for d in range(D)]
        loads = [(d, t) for d, t in loads if t]
        if not loads:
            continue
        peak = model.NewIntVar(0, P, f"peak_{f['id']}")
        for _d, terms in loads:
            model.Add(sum(L * v for L, v in terms) <= peak)
        obj.append(W_FACULTY_PEAK * peak)

    for sec_id in sec:                                                            # S1
        for d in range(D):
            occ, before, after = [], [], []
            for p in range(P):
                o = model.NewBoolVar(f"o_{sec_id}_{d}_{p}")
                model.Add(o == sum(sec_cells.get((sec_id, d, p), [])))
                occ.append(o)
                before.append(model.NewBoolVar(f"h_{sec_id}_{d}_{p}"))
                after.append(model.NewBoolVar(f"t_{sec_id}_{d}_{p}"))
            for p in range(P):
                model.Add(before[p] >= occ[p])
                model.Add(after[p] >= occ[p])
                if p > 0:
                    model.Add(before[p] >= before[p - 1])
                if p < P - 1:
                    model.Add(after[p] >= after[p + 1])
                gap = model.NewBoolVar(f"gap_{sec_id}_{d}_{p}")
                model.Add(gap >= before[p] + after[p] - 1 - occ[p])
                obj.append(W_GAP * gap)

    model.Minimize(sum(obj))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit)
    solver.parameters.num_workers = workers
    status = solver.Solve(model)
    name = solver.StatusName(status)

    total_sessions = len(sessions) + sum(g["hours"] for g in electives)
    stats = {"sessions": total_sessions, "wall_time": round(solver.WallTime(), 2), "objective": None}
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        stats["objective"] = solver.ObjectiveValue()
        entries = []
        for s in sessions:
            for d, p, rid, v in placements[s["sid"]]:
                if solver.Value(v):
                    block = f"b{s['sid']}" if s["len"] > 1 else None
                    for k in range(s["len"]):
                        entries.append({"assignment_id": s["a"]["id"], "option_id": None, "day": d,
                                        "period": p + k, "room_id": rid, "block_id": block})
                    break
        for oid, d, p, rid, v in elective_x:
            if solver.Value(v):
                entries.append({"assignment_id": None, "option_id": oid, "day": d, "period": p,
                                "room_id": rid, "block_id": None})
        chosen = dict(explicit)
        for (sec_id, rid), v in class_var.items():
            if solver.Value(v):
                chosen[sec_id] = rid
        return {"success": True, "status": name, "entries": entries, "problems": [], "stats": stats,
                "section_rooms": chosen}

    if status == cp_model.INFEASIBLE:
        msg = ["The rules cannot all be satisfied together. Common causes: a teacher who is needed in two places in "
               "every free period, too few rooms for the elective groups running together, a classroom shared by "
               "several sections, or a lab block that does not fit before or after lunch. Try choosing classrooms "
               "as 'Auto', adding rooms, freeing teacher slots or reducing hours."]
    else:
        msg = [f"No solution found within {time_limit}s. Increase the time limit or relax constraints."]
    return {"success": False, "status": name, "entries": [], "problems": msg, "stats": stats, "section_rooms": {}}
