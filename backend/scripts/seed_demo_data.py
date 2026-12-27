"""Fill unattempted online quiz attempts for a demo classroom.

Run inside the API container (or from backend with the venv):

    python -m scripts.seed_demo_data
    python -m scripts.seed_demo_data --classroom-id <uuid>

The script is idempotent and non-destructive. It only fills missing attempts on
online quizzes that already exist in the classroom: every enrolled student who
has not submitted an attempt yet gets a realistic deterministic attempt. Existing
quiz definitions, existing attempts, assessment marks, classifications, analyses
and intervention plans are never created, modified or recomputed.
"""
from __future__ import annotations

import argparse
import random
import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import (
    Classroom, ClassroomEnrollment, PeriodicTest, PeriodicTestResult,
    StudentProfile, Subject, User,
)


def _pick_classroom(db: Session, classroom_id: str | None, faculty_email: str | None) -> Classroom:
    if classroom_id:
        classroom = db.get(Classroom, uuid.UUID(classroom_id))
        if classroom is None or classroom.archived_at is not None:
            raise SystemExit(f"Active classroom {classroom_id} was not found.")
        return classroom

    stmt = select(Classroom).where(Classroom.archived_at.is_(None))
    if faculty_email:
        owner = db.scalar(select(User).where(func.lower(User.email) == faculty_email.lower()))
        if owner is None:
            raise SystemExit(f"No user found for {faculty_email}.")
        stmt = stmt.where(Classroom.owner_id == owner.id)
    rooms = db.scalars(stmt.order_by(Classroom.created_at.desc())).all()
    if not rooms:
        raise SystemExit("No active classroom found. Create a classroom and enroll students first.")
    if len(rooms) == 1:
        return rooms[0]

    def enrollment_count(room: Classroom) -> int:
        return int(db.scalar(select(func.count()).select_from(ClassroomEnrollment).where(
            ClassroomEnrollment.classroom_id == room.id,
        )) or 0)

    return max(rooms, key=lambda room: (enrollment_count(room), room.created_at))


def _enrolled_students(db: Session, classroom: Classroom) -> list[tuple[User, StudentProfile]]:
    rows = db.execute(
        select(User, StudentProfile)
        .join(StudentProfile, StudentProfile.user_id == User.id)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == User.id)
        .where(ClassroomEnrollment.classroom_id == classroom.id)
        .order_by(StudentProfile.roll_number, User.full_name)
    ).all()
    return [(user, profile) for user, profile in rows]


def _student_abilities(
    classroom: Classroom, students: list[tuple[User, StudentProfile]],
) -> dict[uuid.UUID, float]:
    """Deterministic ability spread so demo attempts look realistic per cohort."""
    rng = random.Random(f"axiom-demo-ability:{classroom.id}")
    abilities: dict[uuid.UUID, float] = {}
    total = len(students)
    for index, (user, _profile) in enumerate(students):
        spread = index / (total - 1) if total > 1 else 0.5
        ability = 0.34 + spread * 0.60
        ability += rng.uniform(-0.04, 0.04)
        abilities[user.id] = max(0.22, min(0.96, ability))
    return abilities


def simulate_attempt(
    test: PeriodicTest, student_id: uuid.UUID, ability: float,
) -> tuple[list[dict], Decimal]:
    """Create deterministic answers and marks for one missing quiz attempt."""
    questions = test.questions or []
    rng = random.Random(f"axiom-demo-attempt:{test.id}:{student_id}")
    probability = max(0.18, min(0.94, ability + 0.05 + rng.uniform(-0.12, 0.12)))
    answers: list[dict] = []
    correct_count = 0
    for question in questions:
        correct_option = int(question["correct_option"])
        if rng.random() < probability:
            selected = correct_option
            correct = True
        else:
            wrong = [
                index for index in range(len(question.get("options") or []))
                if index != correct_option
            ]
            if not wrong:
                selected = correct_option
                correct = True
            else:
                selected = rng.choice(wrong)
                correct = False
        correct_count += int(correct)
        answers.append({
            "question_id": question["id"],
            "selected_option": selected,
            "is_correct": correct,
            "topic_id": question.get("topic_id"),
        })
    total = Decimal(len(questions))
    marks = (Decimal(correct_count) * Decimal(test.max_marks) / total).quantize(Decimal("0.01"))
    return answers, marks


def _fill_attempts(
    db: Session,
    tests: list[PeriodicTest],
    students: list[tuple[User, StudentProfile]],
    abilities: dict[uuid.UUID, float],
) -> tuple[int, int]:
    now = datetime.now(timezone.utc)
    total_simulated = 0
    total_kept = 0
    for test in tests:
        questions = test.questions or []
        if not questions:
            continue
        results = {
            row.student_id: row
            for row in db.scalars(select(PeriodicTestResult).where(
                PeriodicTestResult.test_id == test.id,
            )).all()
        }
        simulated = 0
        kept = 0
        created = 0
        for user, _profile in students:
            result = results.get(user.id)
            if result is not None and result.marks is not None:
                # Keep every attempt already submitted by a real or simulated student.
                kept += 1
                continue
            if result is None:
                result = PeriodicTestResult(
                    test_id=test.id, student_id=user.id, answers=[],
                )
                db.add(result)
                results[user.id] = result
                created += 1
            answers, marks = simulate_attempt(test, user.id, abilities.get(user.id, 0.6))
            result.marks = marks
            result.answers = answers
            result.recorded_by = None
            result.recorded_at = now
            simulated += 1
        db.flush()
        total_simulated += simulated
        total_kept += kept
        print(
            f"Quiz '{test.title}' ({len(questions)} questions): "
            f"{simulated} missing attempt(s) filled, {kept} existing attempt(s) kept, "
            f"{created} new row(s) created."
        )
    db.commit()
    return total_simulated, total_kept


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--classroom-id", default=None, help="Classroom UUID (default: busiest active room)")
    parser.add_argument("--faculty-email", default=None, help="Pick a classroom owned by this faculty email")
    args = parser.parse_args()

    with SessionLocal() as db:
        classroom = _pick_classroom(db, args.classroom_id, args.faculty_email)
        subject = db.get(Subject, classroom.subject_id)
        if subject is None:
            raise SystemExit("Classroom subject is missing.")
        students = _enrolled_students(db, classroom)
        if not students:
            raise SystemExit("This classroom has no enrolled students. Import the roster first.")
        print(
            f"Classroom: {subject.subject_code} {subject.subject_name} · "
            f"section {classroom.section} · {len(students)} students"
        )

        tests = list(db.scalars(select(PeriodicTest).where(
            PeriodicTest.classroom_id == classroom.id,
            func.jsonb_array_length(PeriodicTest.questions) > 0,
        ).order_by(PeriodicTest.created_at)).all())
        if not tests:
            print(
                "No online quizzes exist in this classroom yet. Create a quiz in Classwork, "
                "then run DemoData again. No marks, classifications, analyses or plans were created."
            )
            return 0

        abilities = _student_abilities(classroom, students)
        simulated, kept = _fill_attempts(db, tests, students, abilities)
        print(
            f"Done. Filled {simulated} missing quiz attempt(s); kept {kept} existing attempt(s) "
            "unchanged. Download the marks list from the classroom Marks tab and upload it "
            "to compute marks-based critical students."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
