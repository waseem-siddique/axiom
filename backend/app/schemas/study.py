"""Read and write models for Module 7 (targets, weekly plans) and Module 8 (tasks)."""
import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Module 7 - target and gap
# --------------------------------------------------------------------------- #
class TargetIn(BaseModel):
    target_percentage: float = Field(ge=0, le=100)
    target_gpa: float | None = Field(default=None, ge=0, le=10)
    note: str | None = Field(default=None, max_length=300)


class GapRouteOut(BaseModel):
    subject_code: str
    subject_name: str
    credits: float
    percent: float
    room_points: float
    points_needed_alone: float
    attendance_blocked: bool = False


class TargetOut(BaseModel):
    term: str
    target_percentage: float
    target_gpa: float | None = None
    note: str | None = None
    is_explicit: bool = False
    default_target_percent: float
    current_percent: float | None = None
    current_gpa: float | None = None
    gap_points: float | None = None
    credits: float = 0
    weighted_points_needed: float | None = None
    weighted_room: float | None = None
    grade_now: str | None = None
    grade_at_target: str | None = None
    single_subject_enough: bool = False
    routes: list[GapRouteOut] = []
    blockers: list[str] = []
    statement: str = ""
    updated_at: datetime | None = None


# --------------------------------------------------------------------------- #
# Module 7 - the week
# --------------------------------------------------------------------------- #
class WeekSessionOut(BaseModel):
    subject_code: str
    subject: str
    topic: str | None = None
    unit_ref: str | None = None
    minutes: int
    focus_note: str | None = None


class TaskOut(BaseModel):
    id: uuid.UUID
    subject_code: str = ""
    subject: str = ""
    topic: str | None = None
    unit_ref: str | None = None
    activity: str
    estimated_minutes: int
    status: str
    difficulty: str | None = None
    task_date: date | None = None
    completed_at: datetime | None = None
    check_in_note: str | None = None
    rescheduled_from: date | None = None


class WeekDayOut(BaseModel):
    date: date
    day_of_week: int
    label: str
    planned_minutes: int = 0
    sessions: list[WeekSessionOut] = []
    tasks: list[TaskOut] = []


class WeekSubjectOut(BaseModel):
    subject_code: str
    subject: str
    sessions: int
    minutes: int


class WeekCountsOut(BaseModel):
    pending: int = 0
    done: int = 0
    missed: int = 0
    recovered: int = 0


class WeekOut(BaseModel):
    id: uuid.UUID
    week_start: date
    week_end: date
    revision_no: int
    status: str
    plan_id: uuid.UUID | None = None
    plan_version: int | None = None
    basis: str = ""
    total_minutes: int = 0
    sessions: int = 0
    days: list[WeekDayOut] = []
    by_subject: list[WeekSubjectOut] = []
    counts: WeekCountsOut


class WeekRequest(BaseModel):
    week_start: date | None = None


# --------------------------------------------------------------------------- #
# Module 8 - tasks, check-ins, progress
# --------------------------------------------------------------------------- #
class CheckInIn(BaseModel):
    status: str
    difficulty: str | None = None
    note: str | None = Field(default=None, max_length=400)
    minutes_spent: int | None = Field(default=None, ge=0, le=600)


class CheckInOut(BaseModel):
    task: TaskOut
    previous_status: str | None = None
    progress: "ProgressOut"


class TaskListOut(BaseModel):
    start: date
    end: date
    today: date
    tasks: list[TaskOut] = []
    today_tasks: list[TaskOut] = []
    overdue: list[TaskOut] = []
    counts: WeekCountsOut
    planned_minutes: int = 0
    completed_minutes: int = 0


class WeekProgressOut(BaseModel):
    tasks: int = 0
    done: int = 0
    planned_minutes: int = 0
    completed_minutes: int = 0


class SubjectProgressOut(BaseModel):
    subject_code: str
    subject: str
    done: int = 0
    total: int = 0


class ProgressOut(BaseModel):
    today: date
    week_start: date
    week_end: date
    counts: WeekCountsOut
    due: int = 0
    completion_rate: float | None = None
    week: WeekProgressOut
    streak_days: int = 0
    per_subject: list[SubjectProgressOut] = []
    difficulty: dict[str, int] = {}


class HistoryItemOut(BaseModel):
    id: uuid.UUID
    task_id: uuid.UUID
    subject_code: str = ""
    subject: str = ""
    activity: str
    task_date: date
    status: str
    difficulty: str | None = None
    note: str | None = None
    minutes_spent: int | None = None
    at: datetime


class MovedTaskOut(BaseModel):
    id: uuid.UUID
    activity: str
    from_date: date
    to_date: date


class UnplacedTaskOut(BaseModel):
    id: uuid.UUID
    activity: str
    task_date: date
    reason: str


class RecoverOut(BaseModel):
    week_start: date
    week_end: date
    moved: list[MovedTaskOut] = []
    unplaced: list[UnplacedTaskOut] = []
    remaining: list[dict] = []


CheckInOut.model_rebuild()
