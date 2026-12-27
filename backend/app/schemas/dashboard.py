"""Read models for the faculty and student dashboards."""
import uuid
from datetime import datetime

from pydantic import BaseModel


class ComponentOut(BaseModel):
    code: str
    name: str
    category: str
    max_marks: float
    weight: float
    marks: float | None = None
    percent: float | None = None
    contribution: float = 0
    recorded: bool = False


class CourseOut(BaseModel):
    subject_code: str
    subject_name: str
    course_type: str
    credits: float | None = None
    semester: int
    cie_marks: float
    cie_max: float
    see_marks: float
    see_max: float
    total_marks: float
    total_max: float
    percent: float
    grade: str
    is_pass: bool
    remarks: list[str] = []
    attendance_percent: float | None = None
    components: list[ComponentOut] = []
    has_data: bool = False
    trend: str | None = None
    band: str | None = None


class AttentionOut(BaseModel):
    level: str
    score: float
    reasons: list[str] = []
    computed_at: datetime | None = None


class TaskOut(BaseModel):
    id: uuid.UUID
    subject: str
    activity: str
    estimated_minutes: int
    status: str
    difficulty: str | None = None
    task_date: str | None = None


class TaskSummaryOut(BaseModel):
    pending: int = 0
    done: int = 0
    missed: int = 0


class StudentHeaderOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    roll_number: str
    semester: int
    programme: str
    mentor_name: str | None = None


class StudentDashboardOut(BaseModel):
    term: str | None
    student: StudentHeaderOut
    attention: AttentionOut | None = None
    target_percentage: float | None = None
    courses: list[CourseOut] = []
    today_tasks: list[TaskOut] = []
    task_summary: TaskSummaryOut
    unread_notifications: int = 0


class FacultyStudentRow(BaseModel):
    id: uuid.UUID
    full_name: str
    roll_number: str
    branch: str | None = None
    semester: int
    attention_level: str
    attention_score: float | None = None
    marks_percent: float | None = None
    attendance_percent: float | None = None
    open_tasks: int = 0
    failed_courses: int = 0


class FacultyStudentListOut(BaseModel):
    count: int
    term: str | None
    students: list[FacultyStudentRow]


class PlanPriorityOut(BaseModel):
    rank: int
    subject: str
    subject_code: str = ""
    topic: str | None = None
    reason: str
    recommended_actions: list[str] = []


class PlanOut(BaseModel):
    id: uuid.UUID
    status: str
    version: int
    evidence_summary: str
    explanation: str
    confidence: float | None = None
    model_name: str | None = None
    engine: str | None = None
    generated_at: datetime
    priorities: list[PlanPriorityOut] = []


class FollowUpOut(BaseModel):
    note: str
    faculty_name: str
    created_at: datetime
    next_review_on: str | None = None


class FacultyStudentDetailOut(BaseModel):
    student: StudentHeaderOut
    attention: AttentionOut | None = None
    target_percentage: float | None = None
    courses: list[CourseOut] = []
    plan: PlanOut | None = None
    follow_up_notes: list[FollowUpOut] = []
    task_summary: TaskSummaryOut
