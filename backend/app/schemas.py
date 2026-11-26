from typing import Literal
from pydantic import BaseModel, Field


class DepartmentIn(BaseModel):
    name: str
    code: str


class FacultyIn(BaseModel):
    name: str
    department_id: int
    max_hours: int = Field(16, ge=1, le=40)
    unavailable: list[list[int]] = []


class SectionIn(BaseModel):
    name: str
    department_id: int
    strength: int = Field(60, ge=1)
    year: int = Field(1, ge=1, le=8)
    class_teacher_id: int | None = None


class RoomIn(BaseModel):
    name: str
    capacity: int = Field(60, ge=1)
    room_type: Literal["theory", "lab"] = "theory"


class SubjectIn(BaseModel):
    code: str
    name: str
    department_id: int
    hours_per_week: int = Field(3, ge=1, le=12)
    subject_type: Literal["theory", "lab"] = "theory"
    block_hours: int | None = Field(None, ge=1, le=8)


class AssignmentIn(BaseModel):
    subject_id: int
    section_id: int
    faculty_id: int | None = None


class ElectiveGroupIn(BaseModel):
    name: str
    hours_per_week: int = Field(4, ge=1, le=10)
    section_ids: list[int] = Field(min_length=1)


class ElectiveOptionIn(BaseModel):
    group_id: int
    subject_id: int
    faculty_id: int
    section_ids: list[int] = []
    strength: int | None = Field(None, ge=1)


class SettingsIn(BaseModel):
    days_per_week: int = Field(5, ge=1, le=6)
    periods_per_day: int = Field(6, ge=2, le=10)
    break_after: int = Field(3, ge=0, le=10)
    department_name: str = ""
    title: str = ""
    session_note: str = ""
    saturday_note: str = ""
    lunch_time: str = ""
    period_times: list[str] = []


class LoginIn(BaseModel):
    username: str
    password: str


class UserIn(BaseModel):
    username: str
    password: str = Field(min_length=6)
    full_name: str = ""
    role: Literal["admin", "faculty", "student"]
    faculty_id: int | None = None
    section_id: int | None = None


class GenerateIn(BaseModel):
    time_limit: int = Field(30, ge=5, le=600)
    section_ids: list[int] | None = None          # None = every section
    room_plan: dict[int, int | None] = {}          # section id -> classroom id, or None for "choose automatically"


class MoveIn(BaseModel):
    day: int
    period: int
    room_id: int


class SwapIn(BaseModel):
    entry_a: int
    entry_b: int


class TeacherIn(BaseModel):
    faculty_id: int
