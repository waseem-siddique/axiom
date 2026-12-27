"""Classroom ownership, enrollment and term progression."""
from __future__ import annotations

import secrets
import re
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import (
    AcademicTerm, AuditLog, Classroom, ClassroomEnrollment, ClassroomEnrollmentSource,
    Department, Programme, Role, StudentProfile, Subject, User, UserStatus,
)

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class ClassroomScopeError(Exception):
    pass


def new_join_code(db: Session) -> str:
    for _ in range(32):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        if db.scalar(select(Classroom.id).where(Classroom.join_code == code)) is None:
            return code
    raise RuntimeError("Could not allocate a unique classroom join code")


def classroom_scope(db: Session, user_id: uuid.UUID, classroom_id: uuid.UUID, *, write: bool = False) -> Classroom:
    """Resolve access for every classroom operation; hide out-of-scope IDs."""
    classroom = db.get(Classroom, classroom_id)
    user = db.get(User, user_id)
    if classroom is None or user is None:
        raise ClassroomScopeError("Classroom not found")
    owns = user.role is Role.FACULTY and classroom.owner_id == user_id
    enrolled = user.role is Role.STUDENT and db.get(ClassroomEnrollment, (classroom_id, user_id)) is not None
    if not (owns or enrolled):
        raise ClassroomScopeError("Classroom not found")
    if write and not owns:
        raise ClassroomScopeError("Only the classroom faculty can make this change")
    if write and classroom.archived_at is not None:
        raise ClassroomScopeError("This classroom is archived")
    return classroom


def create_classroom(db: Session, *, owner_id: uuid.UUID, subject_id: uuid.UUID,
                     term_id: uuid.UUID, section: str) -> Classroom:
    subject = db.get(Subject, subject_id)
    term = db.get(AcademicTerm, term_id)
    if subject is None or subject.regulation != "R23":
        raise ValueError("Choose a subject from the R23 catalogue")
    if term is None:
        raise ValueError("Choose an academic term")
    if subject.semester != term.semester_number:
        raise ValueError("The subject semester must match the academic term")
    classroom = Classroom(
        subject_id=subject.id,
        section=section.strip().upper(),
        term_id=term.id,
        semester=term.semester_number,
        academic_year=term.academic_year,
        owner_id=owner_id,
        join_code=new_join_code(db),
        join_code_active=True,
    )
    db.add(classroom)
    db.commit()
    db.refresh(classroom)
    return classroom


def join_classroom(db: Session, *, student_id: uuid.UUID, code: str) -> ClassroomEnrollment:
    classroom = db.scalar(select(Classroom).where(
        Classroom.join_code == code.strip().upper(), Classroom.join_code_active.is_(True),
        Classroom.archived_at.is_(None),
    ))
    if classroom is None:
        raise ValueError("That join code is inactive or does not match a classroom")
    student = db.get(StudentProfile, student_id)
    subject = db.get(Subject, classroom.subject_id)
    if student is None or subject is None or student.programme_id != subject.programme_id:
        raise ValueError("This classroom is not for your programme")
    enrollment = db.get(ClassroomEnrollment, (classroom.id, student_id))
    if enrollment is None:
        enrollment = ClassroomEnrollment(
            classroom_id=classroom.id, student_id=student_id,
            source=ClassroomEnrollmentSource.CODE,
        )
        db.add(enrollment)
    student.semester = classroom.semester
    student.academic_year = classroom.academic_year
    db.commit()
    db.refresh(enrollment)
    return enrollment


def import_roll_list(db: Session, classroom: Classroom, *, actor_id: uuid.UUID,
                     filename: str, data: bytes) -> dict:
    from app.services import imports as import_service

    if not filename.lower().endswith((".csv", ".xlsx")):
        raise ValueError("Choose a CSV or XLSX student list")
    aliases = {
        "roll_number": {
            "roll", "roll number", "roll no", "roll no.", "roll_number", "rollnumber",
            "rollno", "roll num", "reg no", "reg no.", "regd no", "regd no.", "regd number",
            "register number", "registration no", "registration no.", "registration number",
            "hall ticket", "hall ticket no", "htno", "ht no", "student roll", "student roll no",
            "student id", "university roll number",
        },
        "full_name": {
            "name", "full name", "full_name", "student name", "student full name",
            "name of the student", "name of student", "candidate name",
        },
        "email": {
            "email", "e-mail", "e mail", "email id", "email address", "student email",
            "mail id", "mail",
        },
        "phone": {
            "phone", "phone no", "phone no.", "phone number", "mobile", "mobile no",
            "mobile no.", "mobile number", "contact no", "contact number", "cell", "cell no",
        },
        "branch": {"branch", "department", "dept", "programme", "program", "course"},
        "year": {"year", "year of study", "year_of_study", "study year", "current year"},
        "semester": {"semester", "sem", "current semester"},
    }

    def header_key(value: str) -> str:
        key = import_service.normalize(value)
        key = re.sub(r"[._-]+", " ", key)
        return re.sub(r"\s+", " ", key).strip()

    normalized_aliases = {
        field: {header_key(name) for name in names} for field, names in aliases.items()
    }
    recognized = set().union(*aliases.values()) | set().union(*normalized_aliases.values())
    headers, rows, _ = import_service.read_table(filename, data, preferred_headers=recognized)
    columns: dict[str, int] = {}
    for field, names in normalized_aliases.items():
        matches = [i for i, header in enumerate(headers) if header_key(header) in names]
        if len(matches) > 1:
            raise ValueError(f"Use only one {field.replace('_', ' ')} column")
        if matches:
            columns[field] = matches[0]
    if "roll_number" not in columns or "full_name" not in columns:
        found = ", ".join(header for header in headers if header) or "none"
        raise ValueError(
            "Include both Roll Number and Full Name columns. "
            f"Found columns: {found[:180]}"
        )

    subject = db.get(Subject, classroom.subject_id)
    if subject is None:
        raise ValueError("This classroom has no subject in the academic catalogue")
    programme = db.get(Programme, subject.programme_id)
    department = db.get(Department, programme.department_id) if programme else None
    enrolled = added = already = created = wrong_programme = invalid = duplicate = 0
    email_conflict = metadata_mismatch = 0
    seen_rolls: set[str] = set()
    output_rows: list[dict] = []

    for row_number, row in enumerate(rows, start=1):
        def value(field: str) -> str:
            index = columns.get(field)
            return row[index].strip() if index is not None and index < len(row) else ""

        roll = import_service.normalize_roll(value("roll_number"))
        name = value("full_name").strip()
        email = value("email").strip().lower()
        phone = value("phone").strip() or None
        if email:
            try:
                from email_validator import EmailNotValidError, validate_email

                email = validate_email(email, check_deliverability=False).normalized.lower()
            except EmailNotValidError:
                invalid += 1
                output_rows.append({"row": row_number, "roll_number": roll, "status": "invalid"})
                continue
        if not roll or len(roll) > 24 or not name or len(name) > 120 or (phone and len(phone) > 20):
            invalid += 1
            output_rows.append({"row": row_number, "roll_number": roll, "status": "invalid"})
            continue
        if roll in seen_rolls:
            duplicate += 1
            output_rows.append({"row": row_number, "roll_number": roll, "status": "duplicate"})
            continue
        seen_rolls.add(roll)

        row_branch = re.sub(r"[^A-Z0-9]", "", value("branch").strip().upper())
        branch_aliases = {
            "AIML": "AIM", "CIVIL": "CIV", "IT": "INF", "CSEDS": "CSD",
            "DATASCIENCE": "CSD",
        }
        row_branch = branch_aliases.get(row_branch, row_branch)
        row_year = value("year").strip()
        row_semester = value("semester").strip()
        if ((row_branch and department and row_branch != department.code.upper())
                or (row_year and row_year.isdigit() and int(row_year) != subject.year_of_study)
                or (row_semester and row_semester.isdigit() and int(row_semester) != classroom.semester)):
            metadata_mismatch += 1
            output_rows.append({"row": row_number, "roll_number": roll, "status": "metadata_mismatch"})
            continue
        if ((row_year and not row_year.isdigit()) or (row_semester and not row_semester.isdigit())):
            invalid += 1
            output_rows.append({"row": row_number, "roll_number": roll, "status": "invalid"})
            continue

        student = db.scalar(select(StudentProfile).where(StudentProfile.roll_number == roll).with_for_update())
        if student is None:
            if email and db.scalar(select(User.id).where(User.email == email)) is not None:
                email_conflict += 1
                output_rows.append({"row": row_number, "roll_number": roll, "status": "email_conflict"})
                continue
            student_user = User(
                email=email or f"{''.join(char.lower() for char in roll if char.isalnum())}@unclaimed.axiom.local",
                password_hash=hash_password(secrets.token_urlsafe(32)),
                full_name=name[:120],
                role=Role.STUDENT,
                status=UserStatus.PENDING,
            )
            db.add(student_user)
            db.flush()
            student = StudentProfile(
                user_id=student_user.id,
                roll_number=roll,
                programme_id=subject.programme_id,
                semester=classroom.semester,
                academic_year=classroom.academic_year,
                phone=phone,
                mentor_id=actor_id,
            )
            db.add(student)
            db.flush()
            created += 1
        elif student.programme_id != subject.programme_id:
            wrong_programme += 1
            output_rows.append({"row": row_number, "roll_number": roll, "status": "wrong_programme"})
            continue
        else:
            student_user = db.get(User, student.user_id)
            if student_user is None or student_user.full_name.strip().casefold() != name.casefold():
                invalid += 1
                output_rows.append({"row": row_number, "roll_number": roll, "status": "name_conflict"})
                continue
            if student.phone is None and phone:
                student.phone = phone
            if student.mentor_id is None:
                student.mentor_id = actor_id

        enrollment = db.get(ClassroomEnrollment, (classroom.id, student.user_id))
        if enrollment is None:
            db.add(ClassroomEnrollment(
                classroom_id=classroom.id, student_id=student.user_id,
                source=ClassroomEnrollmentSource.IMPORT,
            ))
            added += 1
        else:
            already += 1
        student.semester = classroom.semester
        student.academic_year = classroom.academic_year
        enrolled += 1
        output_rows.append({
            "row": row_number,
            "roll_number": roll,
            "status": "created" if student_user.status is UserStatus.PENDING else "enrolled",
        })
    db.add(AuditLog(
        actor_id=actor_id, action="CLASSROOM_ROSTER_IMPORT", entity_type="classroom",
        entity_id=classroom.id,
        meta={"filename": filename[:255], "added": added, "created": created,
              "already_enrolled": already, "wrong_programme": wrong_programme},
    ))
    db.commit()
    return {
        "added": added, "created": created, "already_enrolled": already,
        "wrong_programme": wrong_programme, "invalid": invalid, "duplicate": duplicate,
        "email_conflict": email_conflict, "metadata_mismatch": metadata_mismatch,
        "enrolled_rows": enrolled, "rows": output_rows, "join_code": classroom.join_code,
    }


def _next_year(year: str) -> str:
    try:
        start, end = (int(part) for part in year.split("-", 1))
        return f"{start + 1}-{(end + 1) % 100:02d}"
    except (ValueError, TypeError):
        return year


def advance_closed_classrooms(db: Session, *, today: date | None = None) -> dict:
    """Advance enrolled students once when the room's linked academic term ends."""
    today = today or date.today()
    closed = db.execute(
        select(Classroom, AcademicTerm)
        .join(AcademicTerm, AcademicTerm.id == Classroom.term_id)
        .where(Classroom.archived_at.is_(None), AcademicTerm.ends_on.is_not(None), AcademicTerm.ends_on <= today)
        .order_by(AcademicTerm.academic_year, AcademicTerm.semester_number, Classroom.id)
        .with_for_update()
    ).all()
    advanced = archived = 0
    now = datetime.now(timezone.utc)
    progressed: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for classroom, term in closed:
        next_semester = 1 if classroom.semester >= 8 else classroom.semester + 1
        next_year = _next_year(classroom.academic_year) if classroom.semester >= 8 else classroom.academic_year
        enrollments = db.scalars(select(ClassroomEnrollment).where(
            ClassroomEnrollment.classroom_id == classroom.id,
        ).with_for_update()).all()
        for enrollment in enrollments:
            student = db.get(StudentProfile, enrollment.student_id)
            if student is None:
                continue
            key = (term.id, student.user_id)
            if key in progressed:
                continue
            progressed.add(key)
            before = {"semester": student.semester, "academic_year": student.academic_year}
            student.semester = next_semester
            student.academic_year = next_year
            db.add(AuditLog(
                action="CLASSROOM_TERM_PROGRESS", entity_type="student_profile",
                entity_id=student.user_id,
                meta={"classroom_id": str(classroom.id), "term_id": str(term.id),
                      "from": before, "to": {"semester": next_semester, "academic_year": next_year}},
            ))
            advanced += 1
        classroom.archived_at = now
        classroom.join_code_active = False
        archived += 1
    db.commit()
    return {"classrooms_closed": archived, "students_advanced": advanced}
