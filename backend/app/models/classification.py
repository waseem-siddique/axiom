"""Stored, explainable classroom classification snapshots."""
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, Numeric, String, text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPrimaryKeyMixin
from app.models.enums import ClassificationBand, classification_band_enum


class StudentClassification(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "student_classifications"
    __table_args__ = (
        Index(
            "uq_student_classification_current",
            "student_id", "classroom_id", unique=True,
            postgresql_where=text("is_current = true"),
        ),
        Index("ix_classification_classroom_computed", "classroom_id", "computed_at"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("student_profiles.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    classroom_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True
    )
    term: Mapped[str] = mapped_column(String(60), nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    band: Mapped[ClassificationBand] = mapped_column(classification_band_enum, nullable=False)
    rank: Mapped[int | None] = mapped_column(Integer)
    cohort_size: Mapped[int] = mapped_column(Integer, nullable=False)
    contributions: Mapped[list | dict] = mapped_column(JSONB, nullable=False, default=list)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
