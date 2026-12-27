"""Module 9 - the notice list.

One row per thing a person needs to see: a plan was written for them, a report
was shared, a test was scheduled, results came back. Notices are written by the
service that did the work, never by the browser.
"""
import uuid
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select
from app.services.faculty_scope import student_ids
from sqlalchemy.orm import Session

from app.models import Notification, NotificationEvent, Role, User


def notify(
    db: Session,
    *,
    recipient_id: uuid.UUID,
    event_type: NotificationEvent,
    title: str,
    body: str | None = None,
    report_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    classroom_id: uuid.UUID | None = None,
    test_id: uuid.UUID | None = None,
) -> Notification:
    row = Notification(
        recipient_id=recipient_id,
        event_type=event_type,
        title=title.strip()[:160],
        body=(body or "").strip() or None,
        report_id=report_id,
        task_id=task_id,
        student_id=student_id,
        classroom_id=classroom_id,
        test_id=test_id,
    )
    db.add(row)
    return row


def notify_many(
    db: Session,
    *,
    recipient_ids: list[uuid.UUID],
    event_type: NotificationEvent,
    title: str,
    body: str | None = None,
    report_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    classroom_id: uuid.UUID | None = None,
    test_id: uuid.UUID | None = None,
) -> int:
    seen: set[uuid.UUID] = set()
    for recipient_id in recipient_ids:
        if recipient_id in seen:
            continue
        seen.add(recipient_id)
        notify(
            db,
            recipient_id=recipient_id,
            event_type=event_type,
            title=title,
            body=body,
            report_id=report_id,
            task_id=task_id,
            student_id=student_id,
            classroom_id=classroom_id,
            test_id=test_id,
        )
    return len(seen)


def visible_to(db: Session, user_id: uuid.UUID):
    belongs = Notification.recipient_id == user_id
    user = db.get(User, user_id)
    if user is not None and user.role is Role.FACULTY:
        return and_(belongs, or_(
            Notification.student_id.in_(student_ids(user_id)),
            and_(Notification.student_id.is_(None), Notification.event_type != NotificationEvent.FOLLOW_UP),
        ))
    return belongs


def list_for(db: Session, user_id: uuid.UUID, *, unread_only: bool = False, limit: int = 50) -> dict:
    query = select(Notification).where(visible_to(db, user_id))
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    rows = db.scalars(query.order_by(Notification.created_at.desc()).limit(limit)).all()
    return {
        "count": len(rows),
        "unread": unread_count(db, user_id),
        "notifications": [
            {
                "id": str(row.id),
                "event_type": row.event_type.value,
                "title": row.title,
                "body": row.body,
                "report_id": str(row.report_id) if row.report_id else None,
                "task_id": str(row.task_id) if row.task_id else None,
                "classroom_id": str(row.classroom_id) if row.classroom_id else None,
                "test_id": str(row.test_id) if row.test_id else None,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "read": row.read_at is not None,
            }
            for row in rows
        ],
    }


def unread_count(db: Session, user_id: uuid.UUID) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Notification)
            .where(visible_to(db, user_id), Notification.read_at.is_(None))
        )
        or 0
    )


def mark_read(db: Session, user_id: uuid.UUID, notification_id: uuid.UUID | None = None) -> int:
    """Mark one notice read, or every notice when no id is given."""
    query = select(Notification).where(
        visible_to(db, user_id), Notification.read_at.is_(None)
    )
    if notification_id is not None:
        query = query.where(Notification.id == notification_id)
    rows = db.scalars(query).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.read_at = now
    db.commit()
    return len(rows)


def faculty_ids(db: Session) -> list[uuid.UUID]:
    """Every faculty account, for a notice that goes to the whole department."""
    return list(db.scalars(select(User.id).where(User.role == Role.FACULTY)).all())
