"""Module 1 - users, role profiles and login sessions."""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, DateTime, ForeignKey, Integer, SmallInteger, String, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utcnow
from app.models.enums import Role, UserStatus, role_enum, user_status_enum


class Department(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)

    programmes: Mapped[list["Programme"]] = relationship(back_populates="department")


class Programme(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "programmes"

    code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )

    department: Mapped[Department] = relationship(back_populates="programmes")


class CurriculumSource(Base):
    """Official source for the programme's curriculum and first intake."""

    __tablename__ = "curriculum_sources"

    programme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programmes.id", ondelete="CASCADE"), primary_key=True
    )
    pdf_url: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_from: Mapped[str] = mapped_column(String(12), nullable=False)


class FacultyDirectoryEntry(UUIDPrimaryKeyMixin, Base):
    """Public department roster entry, never an authentication identity."""

    __tablename__ = "faculty_directory_entries"
    __table_args__ = (UniqueConstraint("department_id", "full_name", name="uq_faculty_directory_name"),)

    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    designation: Mapped[str] = mapped_column(String(180), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Login identity. Role-specific attributes live in the profile tables."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[Role] = mapped_column(role_enum, nullable=False)
    status: Mapped[UserStatus] = mapped_column(
        user_status_enum, nullable=False, default=UserStatus.ACTIVE
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Compatibility flag for legacy accounts that require a password update.
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    avatar_path: Mapped[str | None] = mapped_column(String(500))
    avatar_content_type: Mapped[str | None] = mapped_column(String(80))
    avatar_size: Mapped[int | None] = mapped_column(Integer)
    preferences: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )

    student_profile: Mapped["StudentProfile | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="StudentProfile.user_id"
    )
    faculty_profile: Mapped["FacultyProfile | None"] = relationship(
        back_populates="user", cascade="all, delete-orphan", foreign_keys="FacultyProfile.user_id"
    )


class StudentProfile(Base, TimestampMixin):
    __tablename__ = "student_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    roll_number: Mapped[str] = mapped_column(String(24), unique=True, nullable=False, index=True)
    programme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programmes.id", ondelete="RESTRICT"), nullable=False
    )
    semester: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    academic_year: Mapped[str | None] = mapped_column(String(12))
    batch_year: Mapped[int | None] = mapped_column(SmallInteger)
    phone: Mapped[str | None] = mapped_column(String(20))
    mentor_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )

    user: Mapped[User] = relationship(back_populates="student_profile", foreign_keys=[user_id])
    mentor: Mapped[User | None] = relationship(foreign_keys=[mentor_id])
    programme: Mapped[Programme] = relationship()


class FacultyProfile(Base, TimestampMixin):
    __tablename__ = "faculty_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    employee_code: Mapped[str] = mapped_column(String(24), unique=True, nullable=False)
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("departments.id", ondelete="RESTRICT"), nullable=False
    )
    designation: Mapped[str | None] = mapped_column(String(80))
    # Extra capabilities beyond the role, e.g. ["REPORTS", "IMPORT"]. Empty means role defaults.
    permission_scope: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)

    user: Mapped[User] = relationship(back_populates="faculty_profile", foreign_keys=[user_id])
    department: Mapped[Department] = relationship()


class AuthSession(UUIDPrimaryKeyMixin, Base):
    """One row per refresh token, so a login can be listed and revoked."""

    __tablename__ = "auth_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(String(64))

    user: Mapped[User] = relationship()
