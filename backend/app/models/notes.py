"""Faculty notes and periodic tests - the two additions for the final delivery.

A note is what a teacher writes for a unit, or for a whole subject. It is
published to students only when the faculty member publishes it, so a draft
stays private.

A periodic test is a class test the department schedules for a subject, usually
because a set of students is slipping in it. The test carries the marks each
student scored, so the improvement is visible against the marks that were there
before the test.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Numeric, SmallInteger, String, Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import PeriodicTestKind, TestAudience, periodic_test_kind_enum, test_audience_enum


class SubjectNote(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Unit-wise or complete notes written by a faculty member for a subject."""

    __tablename__ = "subject_notes"
    __table_args__ = (
        CheckConstraint("unit_no IS NULL OR unit_no >= 0", name="ck_note_unit"),
        CheckConstraint("length(btrim(title)) > 0", name="ck_note_title"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # NULL means a complete-subject note rather than one unit's notes.
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL")
    )
    unit_no: Mapped[int | None] = mapped_column(SmallInteger)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subject: Mapped["Subject"] = relationship()  # noqa: F821
    topic: Mapped["SyllabusTopic | None"] = relationship()  # noqa: F821
    author: Mapped["User"] = relationship()  # noqa: F821

    @property
    def scope_label(self) -> str:
        return f"Unit {self.unit_no}" if self.unit_no is not None else "Complete subject"


class PeriodicTest(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A class test for one subject, aimed at everyone or at the students who lag."""

    __tablename__ = "periodic_tests"
    __table_args__ = (
        CheckConstraint("max_marks > 0", name="ck_test_max_marks"),
        CheckConstraint("unit_from >= 0 AND unit_to >= 0", name="ck_test_units"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Legacy tests remain unscoped; classroom-created tests are visible only
    # inside the room that owns them.
    classroom_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("classrooms.id", ondelete="CASCADE"), index=True
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL"), index=True
    )
    unit_ref: Mapped[str | None] = mapped_column(String(80))
    kind: Mapped[PeriodicTestKind] = mapped_column(
        periodic_test_kind_enum, nullable=False, default=PeriodicTestKind.UNIT,
        server_default=PeriodicTestKind.UNIT.value,
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    syllabus_scope: Mapped[str | None] = mapped_column(String(200))
    unit_from: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    unit_to: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    scheduled_on: Mapped[date] = mapped_column(Date, nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=20)
    audience: Mapped[TestAudience] = mapped_column(
        test_audience_enum, nullable=False, default=TestAudience.ALL
    )
    # Why this test exists: the analysis that picked the audience.
    rationale: Mapped[str | None] = mapped_column(Text)
    questions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    created_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )

    subject: Mapped["Subject"] = relationship()  # noqa: F821
    results: Mapped[list["PeriodicTestResult"]] = relationship(
        back_populates="test", cascade="all, delete-orphan"
    )


class PeriodicTestResult(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "periodic_test_results"
    __table_args__ = (
        UniqueConstraint("test_id", "student_id", name="uq_test_result_student"),
    )

    test_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("periodic_tests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # The student's marks in this subject before the test, kept so improvement is
    # measured against the number the test was meant to move.
    baseline_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    remarks: Mapped[str | None] = mapped_column(Text)
    answers: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    recorded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )

    test: Mapped[PeriodicTest] = relationship(back_populates="results")
