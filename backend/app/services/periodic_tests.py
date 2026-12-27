"""Periodic tests: class tests aimed at the subjects a student is losing.

The point is not another mark sheet. A test is scheduled for a subject, the
audience defaults to the students the analysis flags in that subject, each row
keeps the marks that student had before the test, and the screen shows whether
the test moved them.

Test marks are kept separate from the R23 assessment record. They are evidence
for a mentor and for the adaptive recommendations, not a component the exam
branch has to accept.
"""
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AcademicRecord, AcademicTerm, AssessmentType, ClassificationBand, Classroom,
    ClassroomEnrollment, ClassroomPost, ClassroomPostKind, NotificationEvent,
    PeriodicTest, PeriodicTestKind, PeriodicTestResult, QualityStatus,
    StudentClassification, StudentProfile, Subject, SyllabusTopic, TestAudience,
    TopicKind, User,
)
from app.services import academics, notifications
from app.services.faculty_scope import student_ids as roster_ids
from app.services.assessment import course_assessments


class TestError(Exception):
    """A periodic-test request that cannot be carried out."""


def term_for_subject(db: Session, subject: Subject) -> AcademicTerm:
    term = academics.current_term(db, subject.semester)
    if term is None:
        raise TestError("No academic term is set up for this subject's semester.")
    return term


def subject_snapshot(db: Session, subject_id: uuid.UUID, term: str, *, faculty_id: uuid.UUID, lock: bool = False) -> list[dict]:
    """Every student taking that subject, with the evidence that says who is losing it."""
    settings = get_settings()
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise TestError("That subject is not in the R23 course structure.")
    query = (select(StudentProfile, User)
        .join(User, User.id == StudentProfile.user_id)
        .where(StudentProfile.semester == subject.semester, StudentProfile.programme_id == subject.programme_id)
        .where(StudentProfile.mentor_id == faculty_id)
        .order_by(StudentProfile.user_id))
    if lock:
        query = query.with_for_update(read=True, of=StudentProfile)
    students = db.execute(query).all()
    rows: list[dict] = []
    for profile, user in students:
        results = {
            result.subject_id: result
            for result in course_assessments(db, user.id, term, profile.semester)
        }
        result = results.get(subject.id)
        percent = result.percent if result and result.has_data else None
        attendance = result.attendance_percent if result else None
        reasons: list[str] = []
        if percent is not None and percent < settings.pass_percent:
            reasons.append(f"{percent:.1f}% in {subject.subject_code}, under the {settings.pass_percent:.0f}% pass mark")
        if attendance is not None and attendance < settings.attendance_floor_percent:
            reasons.append(f"attendance {attendance:.0f}%, under the {settings.attendance_floor_percent:.0f}% rule")
        if result is not None and result.has_data and not result.is_pass:
            reasons.append("currently not passing the course")
        rows.append(
            {
                "student_id": str(user.id),
                "full_name": user.full_name,
                "roll_number": profile.roll_number,
                "percent": round(percent, 1) if percent is not None else None,
                "attendance_percent": round(attendance, 1) if attendance is not None else None,
                "grade": result.grade if result and result.has_data else None,
                "is_pass": bool(result.is_pass) if result and result.has_data else None,
                "lacking": bool(reasons),
                "reasons": reasons,
            }
        )
    rows.sort(key=lambda row: (not row["lacking"], row["percent"] if row["percent"] is not None else 101))
    return rows


def create_test(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    subject_id: uuid.UUID,
    title: str,
    scheduled_on: date,
    max_marks: Decimal | float,
    unit_from: int = 0,
    unit_to: int = 0,
    syllabus_scope: str | None = None,
    audience: str = "TARGETED",
    student_ids: list[uuid.UUID] | None = None,
) -> dict:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise TestError("That subject is not in the R23 course structure.")
    term = term_for_subject(db, subject).name
    if not (title or "").strip():
        raise TestError("Give the test a title.")
    max_value = Decimal(str(max_marks))
    if max_value <= 0 or max_value > 200:
        raise TestError("Max marks must be between 1 and 200.")

    audience_enum = (
        TestAudience.ALL if str(audience).upper() == "ALL" else TestAudience.TARGETED
    )
    snapshot = subject_snapshot(db, subject.id, term, faculty_id=faculty_id, lock=True)
    eligible = {row["student_id"] for row in snapshot}
    if any(str(student_id) not in eligible for student_id in student_ids or []):
        raise TestError("One or more selected students are not on your roster for this subject.")

    if audience_enum is TestAudience.ALL:
        if not snapshot:
            raise TestError("No students on your roster are taking that subject.")
        chosen = snapshot
        rationale = f"Scheduled for the students on your roster in semester {subject.semester} of {subject.subject_code}."
    else:
        wanted = {str(sid) for sid in (student_ids or [])}
        if wanted:
            chosen = [row for row in snapshot if row["student_id"] in wanted]
        else:
            chosen = [row for row in snapshot if row["lacking"]]
        if not chosen:
            raise TestError(
                f"No student is flagged in {subject.subject_code}, so there is nobody to target. "
                "Schedule it for your roster instead."
            )
        rationale = "This test is targeted. Each student keeps their own earlier marks for comparison."

    test = PeriodicTest(
        subject_id=subject.id,
        term=term,
        title=title.strip()[:160],
        syllabus_scope=(syllabus_scope or "").strip() or None,
        unit_from=max(0, int(unit_from or 0)),
        unit_to=max(0, int(unit_to or 0)),
        scheduled_on=scheduled_on,
        max_marks=max_value,
        audience=audience_enum,
        rationale=rationale,
        created_by=faculty_id,
    )
    db.add(test)
    db.flush()

    for row in chosen:
        baseline = row["percent"]
        db.add(
            PeriodicTestResult(
                test_id=test.id,
                student_id=uuid.UUID(row["student_id"]),
                baseline_percent=Decimal(str(baseline)) if baseline is not None else None,
                recorded_by=faculty_id,
            )
        )

    notifications.notify_many(
        db,
        recipient_ids=[uuid.UUID(row["student_id"]) for row in chosen],
        event_type=NotificationEvent.TASK,
        title=f"{subject.subject_code}: {test.title} on {scheduled_on.isoformat()}",
        body=(
            f"A {max_value:g}-mark test is scheduled in {subject.subject_name}"
            + (f" on units {test.unit_from} to {test.unit_to}" if test.unit_to else "")
            + ". Your faculty has notes for this subject under Notes."
        ),
    )
    db.commit()
    return test_detail(db, test.id, faculty_id=faculty_id)


def _parse_unit_topic(db: Session, subject_id: uuid.UUID, unit_ref: str | None) -> SyllabusTopic | None:
    raw = (unit_ref or "").strip()
    if not raw:
        return None
    try:
        topic_uuid = uuid.UUID(raw)
    except ValueError:
        topic_uuid = None
    if topic_uuid is not None:
        return db.scalar(select(SyllabusTopic).where(
            SyllabusTopic.subject_id == subject_id,
            SyllabusTopic.kind == TopicKind.UNIT,
            SyllabusTopic.id == topic_uuid,
        ))
    cleaned = raw.lower().removeprefix("unit").strip()
    if not cleaned.isdigit():
        return None
    return db.scalar(select(SyllabusTopic).where(
        SyllabusTopic.subject_id == subject_id,
        SyllabusTopic.kind == TopicKind.UNIT,
        SyllabusTopic.unit_no == int(cleaned),
    ).order_by(SyllabusTopic.position).limit(1))


def create_classroom_topic_test(
    db: Session,
    classroom: Classroom,
    *,
    faculty_id: uuid.UUID,
    title: str,
    scheduled_on: date,
    max_marks: Decimal | float,
    kind: str = "TOPIC",
    topic_id: uuid.UUID | None = None,
    unit_ref: str | None = None,
) -> dict:
    """Schedule a classroom unit/topic test only for its current critical cohort."""
    if classroom.owner_id != faculty_id or classroom.archived_at is not None:
        raise TestError("This classroom is unavailable for test scheduling")
    try:
        kind_value = PeriodicTestKind(kind)
    except ValueError:
        raise TestError("A classroom support test is TOPIC or UNIT") from None
    if kind_value not in (PeriodicTestKind.TOPIC, PeriodicTestKind.UNIT):
        raise TestError("A classroom support test is TOPIC or UNIT")
    subject = db.get(Subject, classroom.subject_id)
    term = db.get(AcademicTerm, classroom.term_id)
    if subject is None or term is None:
        raise TestError("Classroom subject or term is unavailable")
    if kind_value is PeriodicTestKind.TOPIC:
        topic = db.get(SyllabusTopic, topic_id) if topic_id else None
        if topic is None or topic.subject_id != classroom.subject_id:
            raise TestError("Choose a syllabus topic from this classroom")
        unit_value = str(topic.unit_no) if topic.unit_no is not None else None
    else:
        topic = _parse_unit_topic(db, classroom.subject_id, unit_ref)
        if topic is None:
            raise TestError("Choose a syllabus unit from this classroom")
        unit_value = str(topic.unit_no) if topic.unit_no is not None else None
    if not (title or "").strip():
        raise TestError("Give the test a title")
    max_value = Decimal(str(max_marks))
    if max_value <= 0 or max_value > 200:
        raise TestError("Max marks must be between 1 and 200")
    critical_ids = list(db.scalars(
        select(StudentClassification.student_id)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == StudentClassification.student_id)
        .where(
            StudentClassification.classroom_id == classroom.id,
            StudentClassification.is_current.is_(True),
            StudentClassification.band == ClassificationBand.CRITICAL,
            ClassroomEnrollment.classroom_id == classroom.id,
        )
        .order_by(StudentClassification.rank, StudentClassification.student_id)
    ).all())
    if not critical_ids:
        raise TestError("No enrolled students are currently classified CRITICAL")

    previous_query = select(PeriodicTestResult, PeriodicTest).join(
        PeriodicTest, PeriodicTest.id == PeriodicTestResult.test_id
    ).where(
        PeriodicTest.classroom_id == classroom.id,
        PeriodicTest.kind == kind_value,
        PeriodicTestResult.marks.is_not(None),
    )
    test = PeriodicTest(
        subject_id=subject.id,
        classroom_id=classroom.id,
        topic_id=topic.id if kind_value is PeriodicTestKind.TOPIC else None,
        unit_ref=unit_value,
        kind=kind_value,
        term=term.name,
        title=title.strip()[:160],
        syllabus_scope=f"{topic.topic_title} (Unit {unit_value})" if unit_value else topic.topic_title,
        unit_from=topic.unit_no or 0,
        unit_to=topic.unit_no or 0,
        scheduled_on=scheduled_on,
        max_marks=max_value,
        audience=TestAudience.TARGETED,
        rationale=(
            "Scheduled for the current critical students in this classroom. Unit weakness uses unit-test results."
            if kind_value is PeriodicTestKind.UNIT else
            "Scheduled for the current critical students in this classroom. Topic weakness is based on topic-wise test results only."
        ),
        created_by=faculty_id,
    )
    db.add(test)
    db.flush()
    for student_id in critical_ids:
        query = previous_query.where(
            PeriodicTest.id != test.id,
            PeriodicTestResult.student_id == student_id,
        )
        if kind_value is PeriodicTestKind.TOPIC:
            query = query.where(PeriodicTest.topic_id == topic.id)
        else:
            query = query.where(PeriodicTest.unit_ref == unit_value)
        previous = db.execute(query.order_by(
            PeriodicTest.scheduled_on.desc(),
            PeriodicTestResult.recorded_at.desc(),
            PeriodicTest.created_at.desc(),
            PeriodicTest.id.desc(),
        ).limit(1)).first()
        prior_percent = (
            Decimal(previous[0].marks) * Decimal("100") / Decimal(previous[1].max_marks)
            if previous else None
        )
        db.add(PeriodicTestResult(
            test_id=test.id,
            student_id=student_id,
            baseline_percent=prior_percent,
            recorded_by=faculty_id,
        ))
    notifications.notify_many(
        db,
        recipient_ids=critical_ids,
        event_type=NotificationEvent.TASK,
        title=f"{subject.subject_code}: {test.title}",
        body=f"A {kind_value.value.lower()} test on {topic.topic_title} is scheduled for {scheduled_on.isoformat()}.",
        classroom_id=classroom.id,
        test_id=test.id,
    )
    db.commit()
    return test_detail(db, test.id, faculty_id=faculty_id)


def _result_rows(db: Session, test: PeriodicTest, *, faculty_id: uuid.UUID | None = None, student_id: uuid.UUID | None = None) -> list[dict]:
    query = (select(PeriodicTestResult, StudentProfile, User)
        .join(StudentProfile, StudentProfile.user_id == PeriodicTestResult.student_id)
        .join(User, User.id == PeriodicTestResult.student_id)
        .where(PeriodicTestResult.test_id == test.id)
        .order_by(User.full_name))
    if faculty_id is not None and test.classroom_id is None:
        query = query.where(StudentProfile.mentor_id == faculty_id)
    if student_id is not None:
        query = query.where(PeriodicTestResult.student_id == student_id)
    rows = db.execute(query).all()
    out: list[dict] = []
    for result, profile, user in rows:
        scored = None
        change = None
        if result.marks is not None:
            scored = float(Decimal(result.marks) / Decimal(test.max_marks) * 100)
            if result.baseline_percent is not None:
                change = round(scored - float(result.baseline_percent), 1)
        from app.core.config import get_settings
        threshold = get_settings().pass_percent
        gap_closed = (
            float(result.baseline_percent) < threshold <= scored
            if test.kind in (PeriodicTestKind.TOPIC, PeriodicTestKind.UNIT, PeriodicTestKind.FOLLOWUP)
            and result.baseline_percent is not None and scored is not None
            else None
        )
        out.append(
            {
                "student_id": str(user.id),
                "full_name": user.full_name,
                "roll_number": profile.roll_number,
                "marks": float(result.marks) if result.marks is not None else None,
                "percent": round(scored, 1) if scored is not None else None,
                "baseline_percent": float(result.baseline_percent)
                if result.baseline_percent is not None
                else None,
                "change": change,
                "gap_closed": gap_closed,
                "remarks": result.remarks,
                "recorded": result.marks is not None,
            }
        )
    return out


def test_detail(db: Session, test_id: uuid.UUID, *, faculty_id: uuid.UUID | None = None, student_id: uuid.UUID | None = None) -> dict:
    test = db.get(PeriodicTest, test_id)
    if test is None or (faculty_id is not None and test.created_by != faculty_id):
        raise TestError("That test no longer exists.")
    subject = db.get(Subject, test.subject_id)
    rows = _result_rows(db, test, faculty_id=faculty_id, student_id=student_id)
    rationale = ("This test is targeted. Compare results with earlier marks."
                 if test.audience is TestAudience.TARGETED else "Scheduled for the class roster.")
    scored = [row for row in rows if row["percent"] is not None]
    improved = [row for row in scored if row["change"] is not None and row["change"] > 0]
    behind = [row for row in scored if row["percent"] < get_settings().pass_percent]
    return {
        "id": str(test.id),
        "subject_id": str(test.subject_id),
        "subject_code": subject.subject_code if subject else "",
        "subject_name": subject.subject_name if subject else "",
        "term": test.term,
        "title": test.title,
        "syllabus_scope": test.syllabus_scope,
        "kind": test.kind.value,
        "topic_id": str(test.topic_id) if test.topic_id else None,
        "unit_ref": test.unit_ref,
        "unit_from": test.unit_from,
        "unit_to": test.unit_to,
        "scheduled_on": test.scheduled_on.isoformat(),
        "max_marks": float(test.max_marks),
        "questions_count": len(test.questions or []),
        "audience": test.audience.value,
        "rationale": rationale,
        "created_at": test.created_at.isoformat() if test.created_at else None,
        "results": rows,
        "summary": {
            "students": len(rows),
            "recorded": len(scored),
            "average_percent": round(sum(row["percent"] for row in scored) / len(scored), 1)
            if scored and student_id is None
            else None,
            "improved": len(improved),
            "still_below_pass": len(behind),
        },
    }


def list_tests(
    db: Session,
    *,
    term: str | None = None,
    faculty_id: uuid.UUID | None = None,
    subject_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    limit: int = 50,
) -> dict:
    query = select(PeriodicTest, Subject).join(Subject, Subject.id == PeriodicTest.subject_id)
    if faculty_id is not None:
        query = query.where(PeriodicTest.created_by == faculty_id)
    if term:
        query = query.where(PeriodicTest.term == term)
    if subject_id is not None:
        query = query.where(PeriodicTest.subject_id == subject_id)
    if student_id is not None:
        query = query.join(
            PeriodicTestResult, PeriodicTestResult.test_id == PeriodicTest.id
        ).where(PeriodicTestResult.student_id == student_id)
    rows = db.execute(
        query.order_by(PeriodicTest.scheduled_on.desc(), PeriodicTest.created_at.desc(), PeriodicTest.id.desc()).limit(limit)
    ).all()

    out: list[dict] = []
    for test, subject in rows:
        detail = test_detail(db, test.id, faculty_id=faculty_id, student_id=student_id)
        entry = {
            "id": str(test.id),
            "subject_id": str(test.subject_id),
            "subject_code": subject.subject_code,
            "subject_name": subject.subject_name,
            "title": test.title,
            "scheduled_on": test.scheduled_on.isoformat(),
            "max_marks": float(test.max_marks),
            "audience": test.audience.value,
            "unit_from": test.unit_from,
            "unit_to": test.unit_to,
            "summary": detail["summary"],
            "rationale": detail["rationale"],
        }
        if student_id is not None:
            mine = next(
                (row for row in detail["results"] if row["student_id"] == str(student_id)), None
            )
            entry["mine"] = mine
        out.append(entry)
    return {"count": len(out), "tests": out}


def record_results(
    db: Session,
    test_id: uuid.UUID,
    entries: list[dict],
    *,
    faculty_id: uuid.UUID,
) -> dict:
    test = db.scalar(select(PeriodicTest).where(PeriodicTest.id == test_id, PeriodicTest.created_by == faculty_id).with_for_update())
    if test is None:
        raise TestError("That test no longer exists.")
    if test.questions:
        raise TestError(
            "Quiz marks are recorded automatically from student attempts and cannot be edited by faculty."
        )
    subject = db.get(Subject, test.subject_id)
    classroom = db.get(Classroom, test.classroom_id) if test.classroom_id else None
    if test.classroom_id and (
        classroom is None or classroom.owner_id != faculty_id or classroom.archived_at is not None
    ):
        raise TestError("This classroom test is unavailable for result updates.")
    existing = {
        result.student_id: result
        for result in db.scalars(
            select(PeriodicTestResult).where(PeriodicTestResult.test_id == test.id)
        ).all()
    }
    requested = {uuid.UUID(str(entry["student_id"])) for entry in entries}
    if classroom is not None:
        permitted = set(db.scalars(
            select(ClassroomEnrollment.student_id)
            .where(ClassroomEnrollment.classroom_id == classroom.id,
                   ClassroomEnrollment.student_id.in_(requested))
            .order_by(ClassroomEnrollment.student_id).with_for_update(read=True)
        ))
    else:
        permitted = set(db.scalars(roster_ids(faculty_id).where(StudentProfile.user_id.in_(requested))
                                   .order_by(StudentProfile.user_id).with_for_update(read=True)))
    if not requested <= permitted or not requested <= existing.keys():
        raise TestError("Results must belong to students on your roster who were scheduled for this test.")
    marked: list[uuid.UUID] = []
    for entry in entries:
        student_id = uuid.UUID(str(entry["student_id"]))
        result = existing[student_id]
        raw = entry.get("marks")
        if raw is None or str(raw).strip() == "":
            result.marks = None
        else:
            marks = Decimal(str(raw))
            if marks < 0 or marks > Decimal(test.max_marks):
                raise TestError(
                    f"Marks {marks} are outside 0 to {test.max_marks:g} for {test.title}."
                )
            result.marks = marks
            marked.append(student_id)
        result.remarks = (entry.get("remarks") or "").strip() or None
        result.recorded_by = faculty_id
        result.recorded_at = datetime.now(timezone.utc)
        if test.kind is PeriodicTestKind.BASELINE:
            record = db.scalar(select(AcademicRecord).where(
                AcademicRecord.student_id == student_id,
                AcademicRecord.subject_id == test.subject_id,
                AcademicRecord.term == test.term,
                AcademicRecord.assessment_type == AssessmentType.BASELINE,
            ).with_for_update())
            if record is None:
                record = AcademicRecord(
                    student_id=student_id, subject_id=test.subject_id, term=test.term,
                    assessment_type=AssessmentType.BASELINE,
                )
                db.add(record)
            record.marks = result.marks
            record.max_marks = test.max_marks
            record.quality_status = QualityStatus.VALID
    if marked and subject is not None:
        notifications.notify_many(
            db,
            recipient_ids=marked,
            event_type=NotificationEvent.REPORT,
            title=f"{subject.subject_code}: {test.title} result is in",
            body="Open Tests to see your marks and what changed against your earlier average.",
            classroom_id=test.classroom_id,
            test_id=test.id,
        )
    db.commit()
    return test_detail(db, test.id, faculty_id=faculty_id)


def delete_test(db: Session, test_id: uuid.UUID, *, faculty_id: uuid.UUID) -> None:
    test = db.scalar(select(PeriodicTest).where(PeriodicTest.id == test_id, PeriodicTest.created_by == faculty_id).with_for_update())
    if test is None:
        raise TestError("That test no longer exists.")
    if test.classroom_id is not None:
        classroom = db.get(Classroom, test.classroom_id)
        if classroom is None or classroom.owner_id != faculty_id:
            raise TestError("That classroom test cannot be deleted.")
    else:
        ids = select(PeriodicTestResult.student_id).where(PeriodicTestResult.test_id == test_id)
        participants = list(db.scalars(select(StudentProfile).where(StudentProfile.user_id.in_(ids))
                                       .order_by(StudentProfile.user_id).with_for_update(read=True)))
        if any(student.mentor_id != faculty_id for student in participants):
            raise TestError("This test contains students who are no longer on your roster. Its results have been preserved.")
    db.delete(test)
    db.commit()
