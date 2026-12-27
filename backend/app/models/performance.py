"""Module 5 - per-subject performance snapshots and student attention flags."""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    AttentionLevel, PerformanceBand, Trend, attention_level_enum, band_enum, trend_enum,
)


class PerformanceSnapshot(UUIDPrimaryKeyMixin, Base):
    """Computed view of one student in one subject for a term."""

    __tablename__ = "performance_snapshots"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "term", name="uq_snapshot_subject_term"),
        CheckConstraint(
            "marks_percent IS NULL OR (marks_percent >= 0 AND marks_percent <= 100)",
            name="ck_snapshot_marks_range",
        ),
        CheckConstraint(
            "attendance_percent IS NULL OR (attendance_percent >= 0 AND attendance_percent <= 100)",
            name="ck_snapshot_attendance_range",
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    marks_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    attendance_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    trend: Mapped[Trend] = mapped_column(trend_enum, nullable=False, default=Trend.STABLE)
    band: Mapped[PerformanceBand] = mapped_column(
        band_enum, nullable=False, default=PerformanceBand.AVERAGE
    )
    # Human-readable evidence lines, e.g. ["Internal 1: 38/100", "Attendance 61%"]
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    subject: Mapped["Subject"] = relationship()  # noqa: F821


class StudentAttention(UUIDPrimaryKeyMixin, Base):
    """Overall attention flag for a student in a term, with the evidence behind it."""

    __tablename__ = "student_attention"
    __table_args__ = (
        UniqueConstraint("student_id", "term", name="uq_attention_student_term"),
        CheckConstraint("score >= 0 AND score <= 100", name="ck_attention_score"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    level: Mapped[AttentionLevel] = mapped_column(
        attention_level_enum, nullable=False, default=AttentionLevel.OK
    )
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    reasons: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
