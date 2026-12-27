"""Module 4 - syllabus topics and shared academic resources."""
import uuid

from sqlalchemy import (
    CheckConstraint, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    CoverageStatus, ResourceScope, TopicKind, coverage_status_enum, resource_scope_enum,
    topic_kind_enum,
)


class SyllabusTopic(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A syllabus unit (or a lab experiment) with the text from the R23 syllabus."""

    __tablename__ = "syllabus_topics"
    __table_args__ = (
        UniqueConstraint("subject_id", "kind", "unit_no", "topic_title", name="uq_topic_per_unit"),
        CheckConstraint("unit_no >= 0", name="ck_topic_unit"),
    )

    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[TopicKind] = mapped_column(
        topic_kind_enum, nullable=False, default=TopicKind.UNIT
    )
    unit_no: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=1)
    topic_title: Mapped[str] = mapped_column(String(200), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)
    coverage_status: Mapped[CoverageStatus] = mapped_column(
        coverage_status_enum, nullable=False, default=CoverageStatus.NOT_STARTED
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    subject: Mapped["Subject"] = relationship(back_populates="topics")  # noqa: F821


class SyllabusResource(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "syllabus_resources"

    subject_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("syllabus_topics.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    resource_uri: Mapped[str | None] = mapped_column(Text)
    access_scope: Mapped[ResourceScope] = mapped_column(
        resource_scope_enum, nullable=False, default=ResourceScope.ALL
    )
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
