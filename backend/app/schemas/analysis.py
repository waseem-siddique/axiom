"""Read models for the analysis (Module 5) and planning (Module 6) screens."""
import uuid
from datetime import datetime

from pydantic import BaseModel


class SignalOut(BaseModel):
    code: str
    severity: str
    detail: str
    points: float = 0


class SubjectAnalysisOut(BaseModel):
    subject_code: str
    subject_name: str
    course_type: str
    credits: float
    semester: int
    percent: float
    grade: str
    is_pass: bool
    band: str
    trend: str
    risk: float
    cie_percent: float
    see_percent: float
    attendance_percent: float | None = None
    attendance_short_by: int | None = None
    missing_components: list[str] = []
    signals: list[SignalOut] = []
    reasons: list[str] = []
    next_step: str | None = None
    has_data: bool = False


class CoverageOut(BaseModel):
    subjects: int = 0
    with_marks: int = 0
    with_attendance: int = 0
    failing: int = 0
    attendance_below_floor: int = 0


class StudentAnalysisOut(BaseModel):
    student_id: uuid.UUID
    full_name: str
    roll_number: str
    term: str
    semester: int
    target_percentage: float
    average_percent: float | None = None
    credit_weighted_percent: float | None = None
    attendance_percent: float | None = None
    risk: float
    score: float
    level: str
    reasons: list[str] = []
    coverage: CoverageOut
    subjects: list[SubjectAnalysisOut] = []
    rules: dict = {}
    computed_at: datetime


class PlanPriorityDetail(BaseModel):
    rank: int
    subject_code: str
    subject: str
    topic: str | None = None
    reason: str
    recommended_actions: list[str] = []


class PlanVersionOut(BaseModel):
    id: uuid.UUID
    version: int
    status: str
    engine: str
    model_name: str | None = None
    generated_at: datetime


class PlanDetail(BaseModel):
    id: uuid.UUID
    student_id: uuid.UUID
    term: str
    version: int
    status: str
    engine: str
    model_name: str | None = None
    confidence: float | None = None
    generated_at: datetime
    evidence_summary: str
    explanation: str
    priorities: list[PlanPriorityDetail] = []
    history: list[PlanVersionOut] = []


class PlanGenerationOut(BaseModel):
    plan: PlanDetail
    engine: dict
    notes: list[str] = []
