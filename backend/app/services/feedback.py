"""Module 10 - feedback on a plan or a report.

A student rates the plan they were given and says what did not fit. That rating
is kept, summarised for the mentor, and used by the adaptive recommendations to
change the next plan instead of being a comment nobody reads.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services.faculty_scope import student_ids
from app.models import Feedback, InterventionPlan, ReportShare, User


class FeedbackError(Exception):
    """A feedback request that cannot be carried out."""


def submit(
    db: Session,
    *,
    user_id: uuid.UUID,
    rating: int,
    comment: str | None = None,
    plan_id: uuid.UUID | None = None,
    report_id: uuid.UUID | None = None,
) -> dict:
    if not 1 <= int(rating) <= 5:
        raise FeedbackError("The rating has to be between 1 and 5.")
    if plan_id is None and report_id is None:
        raise FeedbackError("Feedback has to be about a plan or a report.")
    if plan_id is not None:
        plan = db.get(InterventionPlan, plan_id)
        if plan is None:
            raise FeedbackError("That plan no longer exists.")
        if plan.student_id != user_id:
            raise FeedbackError("That plan belongs to another student.")
    if report_id is not None and not db.scalar(select(ReportShare.id).where(
        ReportShare.report_id == report_id, ReportShare.shared_with_id == user_id,
    ).limit(1)):
        raise FeedbackError("That report was not shared with you.")
    row = Feedback(
        plan_id=plan_id,
        report_id=report_id,
        submitted_by=user_id,
        rating=int(rating),
        comment=(comment or "").strip() or None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    return feedback_out(row, db.get(User, user_id))


def feedback_out(row: Feedback, author: User | None = None) -> dict:
    return {
        "id": str(row.id),
        "plan_id": str(row.plan_id) if row.plan_id else None,
        "report_id": str(row.report_id) if row.report_id else None,
        "rating": row.rating,
        "comment": row.comment,
        "submitted_by": str(row.submitted_by),
        "submitted_by_name": author.full_name if author else "",
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def for_plan(db: Session, plan_id: uuid.UUID) -> dict:
    rows = db.execute(
        select(Feedback, User)
        .join(User, User.id == Feedback.submitted_by)
        .where(Feedback.plan_id == plan_id)
        .order_by(Feedback.created_at.desc())
    ).all()
    ratings = [row.rating for row, _user in rows]
    return {
        "count": len(rows),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "entries": [feedback_out(row, user) for row, user in rows],
    }


def for_student(db: Session, student_id: uuid.UUID, limit: int = 20) -> dict:
    rows = db.execute(
        select(Feedback, User)
        .join(User, User.id == Feedback.submitted_by)
        .where(Feedback.submitted_by == student_id)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
    ).all()
    ratings = [row.rating for row, _user in rows]
    return {
        "count": len(rows),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "entries": [feedback_out(row, user) for row, user in rows],
    }


def recent_ratings(db: Session, student_id: uuid.UUID, limit: int = 3) -> list[int]:
    rows = db.scalars(
        select(Feedback)
        .where(Feedback.submitted_by == student_id)
        .order_by(Feedback.created_at.desc())
        .limit(limit)
    ).all()
    return [row.rating for row in rows]


def all_for_faculty(db: Session, faculty_id: uuid.UUID, limit: int = 40) -> dict:
    """Every rating from the current roster, newest first, with the student named."""
    rows = db.execute(
        select(Feedback, User)
        .join(User, User.id == Feedback.submitted_by)
        .where(Feedback.submitted_by.in_(student_ids(faculty_id)))
        .order_by(Feedback.created_at.desc())
        .limit(limit)
    ).all()
    ratings = [row.rating for row, _user in rows]
    by_rating = {star: 0 for star in range(1, 6)}
    for rating in ratings:
        by_rating[rating] = by_rating.get(rating, 0) + 1
    return {
        "count": len(rows),
        "average_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "distribution": by_rating,
        "entries": [feedback_out(row, user) for row, user in rows],
    }
