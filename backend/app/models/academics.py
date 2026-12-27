"""Modules 3 and 5 - academic terms, subjects, imported records and import validation."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String,
    Text, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    AssessmentType, CourseCategory, CourseType, ImportKind, ImportStatus, IssueType,
    QualityStatus, assessment_type_enum, course_category_enum, course_type_enum,
    import_kind_enum, import_status_enum, issue_type_enum, quality_status_enum,
)


class AcademicTerm(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "academic_terms"

    name: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    academic_year: Mapped[str] = mapped_column(String(12), nullable=False)
    semester_number: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    is_current: Mapped[bool] = mapped_column(nullable=False, default=False)


class Subject(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A course from the R23 course structure: code, title, L-T-P-C and its syllabus."""

    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("programme_id", "subject_code", name="uq_subject_code_per_programme"),
        CheckConstraint("credits IS NULL OR credits >= 0", name="ck_subject_credits"),
        CheckConstraint("semester >= 1 AND semester <= 8", name="ck_subject_semester"),
    )

    programme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programmes.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    subject_code: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    subject_name: Mapped[str] = mapped_column(String(160), nullable=False)
    semester: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    year_of_study: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    credits: Mapped[Decimal | None] = mapped_column(Numeric(4, 2))
    lecture_hours: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    tutorial_hours: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    practical_hours: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    course_type: Mapped[CourseType] = mapped_column(
        course_type_enum, nullable=False, default=CourseType.THEORY
    )
    course_category: Mapped[CourseCategory] = mapped_column(
        course_category_enum, nullable=False, default=CourseCategory.PC
    )
    regulation: Mapped[str] = mapped_column(String(8), nullable=False, default="R23")
    is_elective: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    elective_group: Mapped[str | None] = mapped_column(String(24))

    programme: Mapped["Programme"] = relationship()  # noqa: F821
    topics: Mapped[list["SyllabusTopic"]] = relationship(  # noqa: F821
        back_populates="subject", cascade="all, delete-orphan"
    )


class ImportBatch(UUIDPrimaryKeyMixin, Base):
    """One faculty upload of a CSV/XLSX file, with its column mapping and row counts."""

    __tablename__ = "import_batches"

    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(12), nullable=False, default="CSV")
    kind: Mapped[ImportKind] = mapped_column(
        import_kind_enum, nullable=False, default=ImportKind.MARKS
    )
    term: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[ImportStatus] = mapped_column(
        import_status_enum, nullable=False, default=ImportStatus.PENDING
    )
    column_mapping: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    total_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    issues: Mapped[list["ImportIssue"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class ImportIssue(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "import_issues"

    batch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("import_batches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    issue_type: Mapped[IssueType] = mapped_column(issue_type_enum, nullable=False)
    issue_detail: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    batch: Mapped[ImportBatch] = relationship(back_populates="issues")


class AcademicRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One component's marks for one student in one subject for one term."""

    __tablename__ = "academic_records"
    __table_args__ = (
        CheckConstraint("marks IS NULL OR marks >= 0", name="ck_record_marks_non_negative"),
        CheckConstraint(
            "marks IS NULL OR max_marks IS NULL OR marks <= max_marks", name="ck_record_marks_max"
        ),
        CheckConstraint(
            "attendance_percent IS NULL OR (attendance_percent >= 0 AND attendance_percent <= 100)",
            name="ck_record_attendance_range",
        ),
        UniqueConstraint(
            "student_id", "subject_id", "term", "assessment_type", name="uq_record_identity"
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    assessment_type: Mapped[AssessmentType] = mapped_column(
        assessment_type_enum, nullable=False, default=AssessmentType.INTERNAL
    )
    marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    max_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), default=100)
    attendance_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    quality_status: Mapped[QualityStatus] = mapped_column(
        quality_status_enum, nullable=False, default=QualityStatus.VALID
    )

    subject: Mapped[Subject] = relationship()


class AttendanceRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Classes held and attended, per student, per subject, per term."""

    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "term", name="uq_attendance_identity"),
        CheckConstraint("conducted_classes >= 0", name="ck_attendance_conducted"),
        CheckConstraint("attended_classes >= 0", name="ck_attendance_attended"),
        CheckConstraint(
            "attended_classes <= conducted_classes", name="ck_attendance_attended_within_conducted"
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    conducted_classes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    attended_classes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_file_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL")
    )
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    subject: Mapped[Subject] = relationship()
