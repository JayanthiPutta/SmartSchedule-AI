from datetime import datetime
from sqlalchemy import String, ForeignKey, JSON, DateTime, UniqueConstraint, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)


class Faculty(Base):
    __tablename__ = "faculty"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    max_hours: Mapped[int] = mapped_column(default=16)  # weekly teaching limit
    unavailable: Mapped[list] = mapped_column(JSON, default=list)  # [[day, period], ...]


class Room(Base):
    __tablename__ = "rooms"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    capacity: Mapped[int] = mapped_column(default=60)
    room_type: Mapped[str] = mapped_column(String(10), default="theory")  # theory | lab


class Section(Base):
    __tablename__ = "sections"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    strength: Mapped[int] = mapped_column(default=60)
    year: Mapped[int] = mapped_column(default=1)
    class_teacher_id: Mapped[int | None] = mapped_column(ForeignKey("faculty.id"), nullable=True)
    # The section's classroom. It is chosen on the Generate page (or left on Auto) and remembered here.
    home_room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id"), nullable=True)


class Subject(Base):
    __tablename__ = "subjects"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    department_id: Mapped[int] = mapped_column(ForeignKey("departments.id"))
    hours_per_week: Mapped[int] = mapped_column(default=3)
    subject_type: Mapped[str] = mapped_column(String(10), default="theory")  # theory | lab
    # Labs only: how many periods in a row one lab session lasts (always on a single day).
    block_hours: Mapped[int | None] = mapped_column(nullable=True)


class Assignment(Base):
    """A compulsory subject: who teaches it to which section. The teacher may be empty (e.g. counselling)."""
    __tablename__ = "assignments"
    __table_args__ = (UniqueConstraint("subject_id", "section_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"))
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculty.id"), nullable=True)
    entries: Mapped[list["TimetableEntry"]] = relationship(cascade="all, delete-orphan", back_populates="assignment")


class ElectiveGroup(Base):
    """Sections that attend an elective at the same time; the options below run in parallel."""
    __tablename__ = "elective_groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    hours_per_week: Mapped[int] = mapped_column(default=4)
    section_ids: Mapped[list] = mapped_column(JSON, default=list)
    options: Mapped[list["ElectiveOption"]] = relationship(cascade="all, delete-orphan", back_populates="group")


class ElectiveOption(Base):
    """One teaching group of an elective: a subject, its teacher and the sections whose students sit in it."""
    __tablename__ = "elective_options"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("elective_groups.id"))
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    faculty_id: Mapped[int] = mapped_column(ForeignKey("faculty.id"))
    section_ids: Mapped[list] = mapped_column(JSON, default=list)  # empty = all sections of the group
    strength: Mapped[int | None] = mapped_column(nullable=True)    # students in this class (optional)
    group: Mapped[ElectiveGroup] = relationship(back_populates="options")
    entries: Mapped[list["TimetableEntry"]] = relationship(cascade="all, delete-orphan", back_populates="option")


class TimetableEntry(Base):
    __tablename__ = "timetable_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int | None] = mapped_column(ForeignKey("assignments.id"), nullable=True)
    option_id: Mapped[int | None] = mapped_column(ForeignKey("elective_options.id"), nullable=True)
    day: Mapped[int]
    period: Mapped[int]
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    block_id: Mapped[str | None] = mapped_column(String(20), nullable=True)  # shared by the periods of one lab session
    assignment: Mapped[Assignment | None] = relationship(back_populates="entries")
    option: Mapped[ElectiveOption | None] = relationship(back_populates="entries")


class Setting(Base):
    __tablename__ = "settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    days_per_week: Mapped[int] = mapped_column(default=5)
    periods_per_day: Mapped[int] = mapped_column(default=6)
    break_after: Mapped[int] = mapped_column(default=3)  # lunch after this many periods
    # Printed on the PDF
    department_name: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    session_note: Mapped[str] = mapped_column(String(200), default="")
    saturday_note: Mapped[str] = mapped_column(String(400), default="")
    lunch_time: Mapped[str] = mapped_column(String(60), default="")
    period_times: Mapped[list] = mapped_column(JSON, default=list)  # one label per period


class GenerationRun(Base):
    __tablename__ = "generation_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    status: Mapped[str] = mapped_column(String(30))
    objective: Mapped[float | None] = mapped_column(nullable=True)
    wall_time: Mapped[float] = mapped_column(default=0.0)
    sessions: Mapped[int] = mapped_column(default=0)
    message: Mapped[str] = mapped_column(Text, default="")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    password_hash: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(10))  # admin | faculty | student
    faculty_id: Mapped[int | None] = mapped_column(ForeignKey("faculty.id"), nullable=True)
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"), nullable=True)
