"""Run:  pytest   (or)   python -m tests.test_solver"""
import json
from pathlib import Path
from app.solver import solve


def sample(hours=4):
    return {
        "days": 5, "periods": 6, "break_after": 3,
        "faculty": [{"id": 1, "name": "A", "max_hours": 16, "unavailable": []},
                    {"id": 2, "name": "B", "max_hours": 16, "unavailable": [[0, 0], [0, 1]]}],
        "sections": [{"id": 1, "name": "S1", "strength": 50, "room_id": None},
                     {"id": 2, "name": "S2", "strength": 50, "room_id": None}],
        "rooms": [{"id": 1, "name": "R1", "capacity": 60, "type": "theory"},
                  {"id": 2, "name": "R2", "capacity": 60, "type": "theory"},
                  {"id": 4, "name": "R3", "capacity": 60, "type": "theory"},
                  {"id": 3, "name": "L1", "capacity": 60, "type": "lab"}],
        "assignments": [
            {"id": 1, "subject_name": "Maths", "subject_type": "theory", "hours": hours, "section_id": 1, "faculty_id": 1},
            {"id": 2, "subject_name": "Maths", "subject_type": "theory", "hours": hours, "section_id": 2, "faculty_id": 1},
            {"id": 3, "subject_name": "Physics", "subject_type": "theory", "hours": 3, "section_id": 1, "faculty_id": 2},
            {"id": 4, "subject_name": "Physics", "subject_type": "theory", "hours": 3, "section_id": 2, "faculty_id": 2},
            {"id": 5, "subject_name": "Lab", "subject_type": "lab", "hours": 2, "section_id": 1, "faculty_id": 2},
            {"id": 6, "subject_name": "Lab", "subject_type": "lab", "hours": 2, "section_id": 2, "faculty_id": 2},
        ],
    }


def with_elective(hours=2):
    """Like the college: one elective period for both sections; HCI-style class for everyone, plus a class per section."""
    d = sample()
    d["faculty"] += [{"id": i, "name": n, "max_hours": 16, "unavailable": []} for i, n in ((3, "C"), (4, "D"), (5, "E"))]
    d["electives"] = [{"id": 1, "name": "Open Elective", "hours": hours, "section_ids": [1, 2], "options": [
        {"id": 1, "subject_name": "HCI", "faculty_id": 3, "section_ids": [], "strength": None},
        {"id": 2, "subject_name": "SPM-1", "faculty_id": 4, "section_ids": [1], "strength": None},
        {"id": 3, "subject_name": "SPM-2", "faculty_id": 5, "section_ids": [2], "strength": None}]}]
    return d


def check_no_clashes(data, entries):
    asg = {a["id"]: a for a in data["assignments"]}
    opts = {o["id"]: (g, o) for g in data.get("electives", []) for o in g["options"]}
    fac, rooms, secs = set(), set(), {}
    for e in entries:
        slot = (e["day"], e["period"])
        if e["assignment_id"] is not None:
            a = asg[e["assignment_id"]]
            f, who, sids = a.get("faculty_id"), ("a", e["assignment_id"], slot), [a["section_id"]]
        else:
            g, o = opts[e["option_id"]]
            f, who, sids = o["faculty_id"], ("g", g["id"]), g["section_ids"]
        if f is not None:
            assert (f,) + slot not in fac, f"teacher clash {f} {slot}"
            fac.add((f,) + slot)
        assert (e["room_id"],) + slot not in rooms, f"room clash {e['room_id']} {slot}"
        rooms.add((e["room_id"],) + slot)
        for s in sids:
            secs.setdefault((s,) + slot, set()).add(who)
    for k, v in secs.items():
        assert len(v) == 1, f"section clash {k}"


def test_generates_conflict_free_timetable():
    data = sample()
    res = solve(data, time_limit=20)
    assert res["success"], res
    assert len(res["entries"]) == sum(a["hours"] for a in data["assignments"])
    check_no_clashes(data, res["entries"])


def test_lab_blocks_are_consecutive_and_avoid_lunch():
    res = solve(sample(), time_limit=20)
    blocks = {}
    for e in res["entries"]:
        if e["block_id"]:
            blocks.setdefault(e["block_id"], []).append(e["period"])
    for periods in blocks.values():
        periods.sort()
        assert periods[1] == periods[0] + 1
        assert not (periods[0] < 3 <= periods[1])


def test_teacher_unavailability_respected():
    data = sample()
    res = solve(data, time_limit=20)
    asg = {a["id"]: a for a in data["assignments"]}
    for e in res["entries"]:
        if asg[e["assignment_id"]]["faculty_id"] == 2:
            assert not (e["day"] == 0 and e["period"] in (0, 1))


def test_overloaded_teacher_is_reported():
    res = solve(sample(hours=12), time_limit=5)
    assert not res["success"] and res["status"] == "INVALID_INPUT"
    assert any("limit" in p for p in res["problems"])


def test_elective_teaching_groups_run_in_parallel():
    data = with_elective(hours=2)
    res = solve(data, time_limit=30)
    assert res["success"], res
    check_no_clashes(data, res["entries"])
    slots = {}
    for e in res["entries"]:
        if e["option_id"] is not None:
            slots.setdefault((e["day"], e["period"]), []).append(e)
    assert len(slots) == 2                                    # two elective periods a week
    for items in slots.values():
        assert {e["option_id"] for e in items} == {1, 2, 3}   # all teaching groups at the same time
        assert len({e["room_id"] for e in items}) == 3        # each in its own room


def test_teacher_in_two_groups_of_one_elective_is_reported():
    data = with_elective()
    data["electives"][0]["options"][2]["faculty_id"] = 4
    res = solve(data, time_limit=5)
    assert res["status"] == "INVALID_INPUT" and any("more than one group" in p for p in res["problems"])


def test_fixed_classrooms_are_used_for_theory():
    data = sample()
    data["sections"][0]["room_id"], data["sections"][1]["room_id"] = 1, 2
    res = solve(data, time_limit=20)
    assert res["success"], res
    asg = {a["id"]: a for a in data["assignments"]}
    home = {1: 1, 2: 2}
    for e in res["entries"]:
        a = asg[e["assignment_id"]]
        if a["subject_type"] == "theory":
            assert e["room_id"] == home[a["section_id"]]


def test_automatic_classrooms_give_each_section_one_room():
    data = sample()
    res = solve(data, time_limit=20)
    asg = {a["id"]: a for a in data["assignments"]}
    used = {1: set(), 2: set()}
    for e in res["entries"]:
        a = asg[e["assignment_id"]]
        if a["subject_type"] == "theory":
            used[a["section_id"]].add(e["room_id"])
    assert all(len(r) == 1 for r in used.values()), used          # a single classroom per section all week
    assert used[1] != used[2]                                      # and different sections get different rooms
    assert set(res["section_rooms"]) == {1, 2}


def test_three_hour_lab_is_one_block_on_one_day():
    data = sample()
    data["assignments"].append({"id": 7, "subject_name": "IT Lab", "subject_type": "lab", "hours": 3, "block_hours": 3,
                                "section_id": 1, "faculty_id": 1})
    res = solve(data, time_limit=20)
    assert res["success"], res
    periods = sorted((e["day"], e["period"]) for e in res["entries"] if e["assignment_id"] == 7)
    assert len(periods) == 3 and len({d for d, _ in periods}) == 1           # same day
    ps = [p for _, p in periods]
    assert ps == list(range(ps[0], ps[0] + 3)) and (ps[-1] < 3 or ps[0] >= 3)  # consecutive, not across lunch


def test_activity_without_a_teacher():
    data = sample()
    data["assignments"].append({"id": 7, "subject_name": "Counselling", "subject_type": "theory", "hours": 1,
                                "section_id": 1, "faculty_id": None})
    res = solve(data, time_limit=20)
    assert res["success"], res
    assert sum(1 for e in res["entries"] if e["assignment_id"] == 7) == 1
    check_no_clashes(data, res["entries"])


def test_busy_slots_are_avoided_when_regenerating_part_of_the_timetable():
    data = sample()
    data["busy"] = {"faculty": [[1, 0, p] for p in range(6)], "rooms": []}     # teacher 1 busy all Monday elsewhere
    res = solve(data, time_limit=20)
    assert res["success"], res
    asg = {a["id"]: a for a in data["assignments"]}
    for e in res["entries"]:
        if asg[e["assignment_id"]]["faculty_id"] == 1:
            assert e["day"] != 0


def college_input():
    """The real IV CSE data (app/college_data.json) in the shape the solver expects."""
    d = json.loads((Path(__file__).parent.parent / "app" / "college_data.json").read_text(encoding="utf-8"))
    fid = {f["name"]: i + 1 for i, f in enumerate(d["faculty"])}
    rid = {r["name"]: i + 1 for i, r in enumerate(d["rooms"])}
    sid = {s["name"]: i + 1 for i, s in enumerate(d["sections"])}
    hours = {s["code"]: s["hours_per_week"] for s in d["subjects"]}
    st = d["settings"]
    return {
        "days": st["days_per_week"], "periods": st["periods_per_day"], "break_after": st["break_after"],
        "faculty": [{"id": fid[f["name"]], "name": f["name"], "max_hours": f["max_hours"], "unavailable": []} for f in d["faculty"]],
        "sections": [{"id": sid[s["name"]], "name": s["name"], "strength": s["strength"], "room_id": None} for s in d["sections"]],
        "rooms": [{"id": rid[r["name"]], "name": r["name"], "capacity": r["capacity"], "type": r["room_type"]} for r in d["rooms"]],
        "assignments": [{"id": i + 1, "subject_name": a["subject"], "subject_type": "theory", "hours": hours[a["subject"]],
                         "block_hours": None, "section_id": sid[a["section"]], "faculty_id": fid.get(a["faculty"])}
                        for i, a in enumerate(d["assignments"])],
        "electives": [{"id": gi + 1, "name": g["name"], "hours": g["hours_per_week"], "section_ids": [sid[x] for x in g["sections"]],
                       "options": [{"id": gi * 10 + oi + 1, "subject_name": o["subject"], "faculty_id": fid[o["faculty"]],
                                    "section_ids": [sid[x] for x in o["sections"]], "strength": None}
                                   for oi, o in enumerate(g["options"])]} for gi, g in enumerate(d["electives"])],
        "busy": {"faculty": [], "rooms": []}, "base_hours": {},
    }


def test_the_real_college_timetable_can_be_generated():
    data = college_input()
    res = solve(data, time_limit=60)
    assert res["success"], res
    check_no_clashes(data, res["entries"])
    per_section = {}
    for e in res["entries"]:
        secs = ([next(a for a in data["assignments"] if a["id"] == e["assignment_id"])["section_id"]]
                if e["assignment_id"] else None)
        if secs:
            per_section[secs[0]] = per_section.get(secs[0], 0) + 1
    assert all(n == 14 for n in per_section.values()), per_section          # 14 regular + 16 elective = 30 per section


if __name__ == "__main__":
    r = solve(college_input(), time_limit=60)
    print(r["status"], r["stats"], r["section_rooms"])
