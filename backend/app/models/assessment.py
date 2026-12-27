"""Assessment model - how a course's marks are split across components.

The R23 pattern the department follows is two mid-term exams plus assignments and
a viva for the internal (CIE) part, and one semester end exam (SEE). Laboratories
are assessed on day-to-day work, an internal lab exam and an external lab exam.
Those weights live in the database, not in code, so the exam branch can change
them without a deploy.
"""
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    Aggregation, AssessmentType, ComponentCategory, CourseType, aggregation_enum,
    assessment_type_enum, component_category_enum, course_type_enum,
)


class AssessmentScheme(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One scheme per course type, e.g. the theory scheme or the laboratory scheme."""

    __tablename__ = "assessment_schemes"
    __table_args__ = (
        UniqueConstraint("regulation", "course_type", name="uq_scheme_regulation_course_type"),
        CheckConstraint("cie_max >= 0 AND see_max >= 0", name="ck_scheme_maxima"),
    )

    regulation: Mapped[str] = mapped_column(String(8), nullable=False, default="R23")
    course_type: Mapped[CourseType] = mapped_column(course_type_enum, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    cie_max: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    see_max: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    min_cie_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=35)
    min_see_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=35)
    min_total_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=40)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    components: Mapped[list["AssessmentComponent"]] = relationship(
        back_populates="scheme", cascade="all, delete-orphan", order_by="AssessmentComponent.display_order"
    )


class AssessmentComponent(UUIDPrimaryKeyMixin, Base):
    """A single marks bucket: Mid-1, Mid-2, assignment, end semester, internal lab exam, and so on."""

    __tablename__ = "assessment_components"
    __table_args__ = (
        UniqueConstraint("scheme_id", "code", name="uq_component_code_per_scheme"),
        CheckConstraint("max_marks > 0", name="ck_component_max_marks"),
        CheckConstraint("weight >= 0", name="ck_component_weight"),
    )

    scheme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("assessment_schemes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    assessment_type: Mapped[AssessmentType] = mapped_column(assessment_type_enum, nullable=False)
    category: Mapped[ComponentCategory] = mapped_column(component_category_enum, nullable=False)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    # Marks this component contributes to the 100-mark course total.
    weight: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False, default=0)
    # Components sharing a group are combined by `aggregation` (the two mids are averaged).
    aggregation_group: Mapped[str | None] = mapped_column(String(24))
    aggregation: Mapped[Aggregation] = mapped_column(
        aggregation_enum, nullable=False, default=Aggregation.SUM
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    scheme: Mapped[AssessmentScheme] = relationship(back_populates="components")
