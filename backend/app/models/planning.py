"""Modules 6 and 7 - targets, explainable intervention plans and weekly study plans."""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String,
    Text, UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import (
    PlanStatus, RevisionTrigger, StudyPlanStatus, plan_status_enum, revision_trigger_enum,
    study_plan_status_enum,
)


class StudentTarget(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "student_targets"
    __table_args__ = (
        UniqueConstraint("student_id", "term", name="uq_target_student_term"),
        CheckConstraint(
            "target_percentage >= 0 AND target_percentage <= 100", name="ck_target_percentage"
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    target_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    target_gpa: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    note: Mapped[str | None] = mapped_column(Text)


class InterventionPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """An explainable plan: evidence, reason, priorities, and a revision chain."""

    __tablename__ = "intervention_plans"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_plan_version"),
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)", name="ck_plan_confidence"
        ),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Set for classroom-owned plans. NULL keeps the existing advisor workflow intact.
    classroom_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("classrooms.id", ondelete="CASCADE"), index=True
    )
    classification_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("student_classifications.id", ondelete="SET NULL")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    target_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("student_targets.id", ondelete="SET NULL")
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[PlanStatus] = mapped_column(
        plan_status_enum, nullable=False, default=PlanStatus.DRAFT
    )
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    model_name: Mapped[str | None] = mapped_column(String(80))
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    parent_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("intervention_plans.id", ondelete="SET NULL")
    )

    priorities: Mapped[list["PlanPriority"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="PlanPriority.priority_rank"
    )
    revisions: Mapped[list["PlanRevision"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan"
    )


class PlanPriority(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "plan_priorities"
    __table_args__ = (CheckConstraint("priority_rank >= 1", name="ck_priority_rank"),)

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intervention_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL")
    )
    focus_kind: Mapped[str] = mapped_column(String(12), nullable=False, default="SUBJECT", server_default="SUBJECT")
    unit_ref: Mapped[str | None] = mapped_column(String(80))
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_actions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    plan: Mapped[InterventionPlan] = relationship(back_populates="priorities")
    subject: Mapped["Subject"] = relationship()  # noqa: F821
    topic: Mapped["SyllabusTopic | None"] = relationship()  # noqa: F821


class PlanRevision(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "plan_revisions"

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intervention_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trigger: Mapped[RevisionTrigger] = mapped_column(
        revision_trigger_enum, nullable=False, default=RevisionTrigger.MANUAL
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    plan: Mapped[InterventionPlan] = relationship(back_populates="revisions")


class StudyPlan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "study_plans"
    __table_args__ = (
        CheckConstraint("week_end >= week_start", name="ck_study_plan_week"),
        CheckConstraint("revision_no >= 1", name="ck_study_plan_revision"),
    )

    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("intervention_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    week_end: Mapped[date] = mapped_column(Date, nullable=False)
    revision_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[StudyPlanStatus] = mapped_column(
        study_plan_status_enum, nullable=False, default=StudyPlanStatus.DRAFT
    )

    items: Mapped[list["StudyPlanItem"]] = relationship(
        back_populates="study_plan", cascade="all, delete-orphan"
    )


class StudyPlanItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "study_plan_items"
    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_item_day"),
        CheckConstraint("planned_minutes > 0", name="ck_item_minutes"),
    )

    study_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL")
    )
    unit_ref: Mapped[str | None] = mapped_column(String(80))
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    focus_note: Mapped[str | None] = mapped_column(Text)

    study_plan: Mapped[StudyPlan] = relationship(back_populates="items")
    subject: Mapped["Subject"] = relationship()  # noqa: F821
