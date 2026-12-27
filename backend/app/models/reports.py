"""Module 9 - academic reports, sharing, faculty follow-up and notifications."""
import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    NotificationEvent, ReportType, notification_event_enum, report_type_enum,
)


class AcademicReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "academic_reports"

    # NULL for a group report that covers several students.
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), index=True
    )
    generated_by: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    report_type: Mapped[ReportType] = mapped_column(
        report_type_enum, nullable=False, default=ReportType.INDIVIDUAL
    )
    term: Mapped[str | None] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    recommendations: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    shares: Mapped[list["ReportShare"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )


class FollowUpReport(UUIDPrimaryKeyMixin, Base):
    """Immutable classroom snapshot for one reporting period."""

    __tablename__ = "follow_up_reports"
    __table_args__ = (UniqueConstraint("classroom_id", "period", name="uq_followup_classroom_period"),)

    classroom_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    period: Mapped[str] = mapped_column(String(40), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ReportShare(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "report_shares"

    report_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("academic_reports.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shared_with_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    shared_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    report: Mapped[AcademicReport] = relationship(back_populates="shares")


class FollowUpNote(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "follow_up_notes"

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    faculty_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("academic_reports.id", ondelete="SET NULL")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    next_review_on: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class Notification(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "notifications"

    recipient_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[NotificationEvent] = mapped_column(
        notification_event_enum, nullable=False, default=NotificationEvent.REMINDER
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    body: Mapped[str | None] = mapped_column(Text)
    report_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("academic_reports.id", ondelete="CASCADE")
    )
    task_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("study_tasks.id", ondelete="CASCADE")
    )
    classroom_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("classrooms.id", ondelete="SET NULL"), index=True
    )
    test_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("periodic_tests.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
