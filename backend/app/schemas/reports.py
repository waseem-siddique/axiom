"""Request bodies for Modules 9 and 10, and for faculty notes and periodic tests."""
import uuid
from datetime import date

from pydantic import BaseModel, Field


class StudentTermRequest(BaseModel):
    student_id: uuid.UUID
    term: str | None = None


class GroupReportRequest(BaseModel):
    term: str | None = None
    semester: int | None = None


class FollowUpIn(BaseModel):
    note: str = Field(min_length=1, max_length=4000)
    next_review_on: date | None = None


class FeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)
    plan_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None


class NoteIn(BaseModel):
    subject_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)
    unit_no: int | None = Field(default=None, ge=0, le=20)
    topic_id: uuid.UUID | None = None
    published: bool = False


class NoteUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    body: str | None = None
    unit_no: int | None = Field(default=None, ge=0, le=20)
    topic_id: uuid.UUID | None = None
    published: bool | None = None
    move_scope: bool = False


class PublishIn(BaseModel):
    published: bool = True


class TestIn(BaseModel):
    subject_id: uuid.UUID
    title: str = Field(min_length=1, max_length=160)
    scheduled_on: date
    max_marks: float = Field(gt=0, le=200)
    unit_from: int = Field(default=0, ge=0, le=20)
    unit_to: int = Field(default=0, ge=0, le=20)
    syllabus_scope: str | None = Field(default=None, max_length=200)
    audience: str = "TARGETED"
    student_ids: list[uuid.UUID] | None = None


class TestResultRow(BaseModel):
    student_id: uuid.UUID
    marks: float | None = None
    remarks: str | None = Field(default=None, max_length=500)


class TestResultsIn(BaseModel):
    results: list[TestResultRow]


class ResolveIn(BaseModel):
    issue_id: uuid.UUID | None = None
