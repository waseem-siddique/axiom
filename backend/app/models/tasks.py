"""Module 8 - daily study tasks and check-ins."""
import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    Difficulty, TaskStatus, difficulty_enum, task_status_enum,
)


class StudyTask(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_tasks"
    __table_args__ = (
        CheckConstraint("estimated_minutes > 0 AND estimated_minutes <= 600", name="ck_task_minutes"),
    )

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intervention_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    study_plan_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("study_plan_items.id", ondelete="SET NULL")
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL")
    )
    unit_ref: Mapped[str | None] = mapped_column(String(80))
    task_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    activity: Mapped[str] = mapped_column(Text, nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    status: Mapped[TaskStatus] = mapped_column(
        task_status_enum, nullable=False, default=TaskStatus.PENDING
    )
    difficulty: Mapped[Difficulty | None] = mapped_column(difficulty_enum)
    check_in_note: Mapped[str | None] = mapped_column(Text)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set when a missed task is moved to a later day, so the recovery is visible
    # on the task itself and not only in the check-in log.
    rescheduled_from_date: Mapped[date | None] = mapped_column(Date)
    classwork_payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)

    subject: Mapped["Subject"] = relationship()  # noqa: F821
    check_ins: Mapped[list["TaskCheckIn"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )


class TaskCheckIn(UUIDPrimaryKeyMixin, Base):
    """Every status change a student records, kept as task history."""

    __tablename__ = "task_check_ins"

    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("study_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[TaskStatus] = mapped_column(task_status_enum, nullable=False)
    difficulty: Mapped[Difficulty | None] = mapped_column(difficulty_enum)
    note: Mapped[str | None] = mapped_column(Text)
    minutes_spent: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    task: Mapped[StudyTask] = relationship(back_populates="check_ins")
