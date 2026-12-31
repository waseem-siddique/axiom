"""Classroom as the teaching and access boundary."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, SmallInteger, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import (
    ClassroomEnrollmentSource, ClassroomPostKind, ClassroomResourceKind,
    classroom_enrollment_source_enum, classroom_post_kind_enum, classroom_resource_kind_enum,
)


class Classroom(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "classrooms"

    subject_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("subjects.id", ondelete="RESTRICT"), nullable=False, index=True)
    section: Mapped[str] = mapped_column(String(32), nullable=False)
    term_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("academic_terms.id", ondelete="RESTRICT"), nullable=False)
    semester: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    academic_year: Mapped[str] = mapped_column(String(12), nullable=False)
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    join_code: Mapped[str] = mapped_column(String(8), nullable=False, unique=True, index=True)
    join_code_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    subject: Mapped["Subject"] = relationship()  # noqa: F821
    term: Mapped["AcademicTerm"] = relationship()  # noqa: F821
    owner: Mapped["User"] = relationship()  # noqa: F821


class ClassroomEnrollment(Base):
    __tablename__ = "classroom_enrollments"
    __table_args__ = (UniqueConstraint("classroom_id", "student_id", name="uq_classroom_enrollment"),)

    classroom_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), primary_key=True)
    student_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("student_profiles.user_id", ondelete="CASCADE"), primary_key=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    source: Mapped[ClassroomEnrollmentSource] = mapped_column(classroom_enrollment_source_enum, nullable=False)


class ClassroomPost(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "classroom_posts"

    classroom_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    kind: Mapped[ClassroomPostKind] = mapped_column(classroom_post_kind_enum, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    attachment_ref: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ClassroomResource(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "resources"

    classroom_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("classrooms.id", ondelete="CASCADE"), nullable=False, index=True)
    kind: Mapped[ClassroomResourceKind] = mapped_column(classroom_resource_kind_enum, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(Text)
    # Keep binaries out of classwork lists. Load only for downloads and extraction.
    file_content: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    url: Mapped[str | None] = mapped_column(Text)
    unit_ref: Mapped[str | None] = mapped_column(String(80))
    size: Mapped[int | None] = mapped_column(Integer)
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    material_meta: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
