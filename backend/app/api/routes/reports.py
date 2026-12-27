"""Module 9 - reports, sharing, faculty follow-up and the notice list."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_faculty, require_student, require_assigned_student, assigned_student_or_404
from app.db.session import get_db
from app.models import FollowUpNote, NotificationEvent, StudentProfile, User
from app.schemas.reports import FollowUpIn, GroupReportRequest, StudentTermRequest
from app.services import notifications, pdf_export
from app.services.faculty_scope import student_ids
from app.services import reports as report_service
from app.services.reports import ReportError

router = APIRouter(tags=["reports"])


def _guard(error: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


# --------------------------------------------------------------------------- #
# Faculty: generate, list, share
# --------------------------------------------------------------------------- #
@router.get("/faculty/reports")
def list_reports(
    student_id: uuid.UUID | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    if student_id is not None:
        assigned_student_or_404(db, user.id, student_id)
    return report_service.list_reports(db, faculty_id=user.id, student_id=student_id)


@router.post("/faculty/reports/individual")
def generate_individual(
    body: StudentTermRequest,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    assigned_student_or_404(db, user.id, body.student_id, lock=True)
    try:
        return report_service.generate_individual(db, body.student_id, body.term, user.id)
    except ReportError as error:
        raise _guard(error) from None


@router.post("/faculty/reports/group")
def generate_group(
    body: GroupReportRequest,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return report_service.generate_group(db, body.term, user.id, body.semester)
    except ReportError as error:
        raise _guard(error) from None


@router.post("/faculty/reports/progress")
def generate_progress(
    body: StudentTermRequest,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    assigned_student_or_404(db, user.id, body.student_id, lock=True)
    try:
        return report_service.generate_progress(db, body.student_id, body.term, user.id)
    except ReportError as error:
        raise _guard(error) from None


@router.get("/faculty/reports/{report_id}")
def read_report(
    report_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    report = report_service.faculty_report(db, report_id, user.id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return report_service.report_out(db, report)


@router.get("/faculty/reports/{report_id}/pdf")
def report_pdf(
    report_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> Response:
    report = report_service.faculty_report(db, report_id, user.id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    data = report_service.report_out(db, report)
    pdf_bytes = pdf_export.render_academic_report_pdf(data)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="axiom-report-{report_id}.pdf"'},
    )


@router.post("/faculty/reports/{report_id}/share")
def share_report(
    report_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    report = report_service.faculty_report(db, report_id, user.id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.student_id is not None:
        assigned_student_or_404(db, user.id, report.student_id, lock=True)
    try:
        return report_service.share_report(db, report_id, actor_id=user.id)
    except ReportError as error:
        raise _guard(error) from None


# --------------------------------------------------------------------------- #
# Student: the reports a mentor shared
# --------------------------------------------------------------------------- #
@router.get("/student/reports")
def my_reports(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> dict:
    return report_service.student_reports(db, user.id)


@router.get("/student/reports/{report_id}")
def my_report(
    report_id: uuid.UUID,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    rows = report_service.student_reports(db, user.id, limit=100)["reports"]
    for row in rows:
        if row["id"] == str(report_id):
            return row
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That report was not shared with you")


@router.get("/student/reports/{report_id}/pdf")
def my_report_pdf(
    report_id: uuid.UUID,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> Response:
    rows = report_service.student_reports(db, user.id, limit=100)["reports"]
    for row in rows:
        if row["id"] == str(report_id):
            pdf_bytes = pdf_export.render_academic_report_pdf(row)
            return Response(
                content=pdf_bytes,
                media_type="application/pdf",
                headers={"Content-Disposition": f'attachment; filename="axiom-report-{report_id}.pdf"'},
            )
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="That report was not shared with you")


# --------------------------------------------------------------------------- #
# Faculty follow-up
# --------------------------------------------------------------------------- #
@router.post("/faculty/students/{student_id}/follow-up", dependencies=[Depends(require_assigned_student)])
def add_follow_up(
    student_id: uuid.UUID,
    body: FollowUpIn,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    if db.get(StudentProfile, student_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    note = FollowUpNote(
        student_id=student_id,
        faculty_id=user.id,
        note=body.note.strip(),
        next_review_on=body.next_review_on,
    )
    db.add(note)
    student = db.get(User, student_id)
    if body.next_review_on is not None:
        notifications.notify(
            db,
            recipient_id=user.id,
            event_type=NotificationEvent.FOLLOW_UP,
            title=f"Review {student.full_name if student else 'a student'} on {body.next_review_on.isoformat()}",
            body=body.note.strip()[:300],
            student_id=student_id,
        )
    db.commit()
    return {
        "id": str(note.id),
        "student_id": str(note.student_id),
        "note": note.note,
        "faculty_name": user.full_name,
        "next_review_on": note.next_review_on.isoformat() if note.next_review_on else None,
        "created_at": note.created_at.isoformat() if note.created_at else None,
    }


@router.get("/faculty/students/{student_id}/follow-up", dependencies=[Depends(require_assigned_student)])
def student_follow_up(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    rows = db.execute(
        select(FollowUpNote, User)
        .join(User, User.id == FollowUpNote.faculty_id)
        .where(FollowUpNote.student_id == student_id)
        .order_by(FollowUpNote.created_at.desc())
        .limit(30)
    ).all()
    return {
        "count": len(rows),
        "notes": [
            {
                "id": str(note.id),
                "note": note.note,
                "faculty_name": faculty.full_name,
                "next_review_on": note.next_review_on.isoformat() if note.next_review_on else None,
                "created_at": note.created_at.isoformat() if note.created_at else None,
            }
            for note, faculty in rows
        ],
    }


@router.get("/faculty/follow-up")
def follow_up_due(
    user: User = Depends(require_faculty), db: Session = Depends(get_db)
) -> dict:
    """Every open review, soonest first, plus the recent notes behind them."""
    from datetime import date

    today = date.today()
    rows = db.execute(
        select(FollowUpNote, User, StudentProfile)
        .join(User, User.id == FollowUpNote.faculty_id)
        .join(StudentProfile, StudentProfile.user_id == FollowUpNote.student_id)
        .where(FollowUpNote.student_id.in_(student_ids(user.id)))
        .order_by(FollowUpNote.next_review_on.nulls_last(), FollowUpNote.created_at.desc())
        .limit(60)
    ).all()
    due = []
    upcoming = []
    for note, faculty, profile in rows:
        student = db.get(User, note.student_id)
        entry = {
            "id": str(note.id),
            "student_id": str(note.student_id),
            "student_name": student.full_name if student else "",
            "roll_number": profile.roll_number,
            "note": note.note,
            "faculty_name": faculty.full_name,
            "next_review_on": note.next_review_on.isoformat() if note.next_review_on else None,
            "created_at": note.created_at.isoformat() if note.created_at else None,
            "overdue": bool(note.next_review_on and note.next_review_on <= today),
        }
        if entry["overdue"]:
            due.append(entry)
        elif note.next_review_on is not None:
            upcoming.append(entry)
    return {"due_count": len(due), "due": due, "upcoming": upcoming[:20], "count": len(rows)}


# --------------------------------------------------------------------------- #
# Notices - both roles
# --------------------------------------------------------------------------- #
@router.get("/notifications")
def my_notices(
    unread_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return notifications.list_for(db, user.id, unread_only=unread_only)


@router.post("/notifications/{notification_id}/read")
def read_notice(
    notification_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    marked = notifications.mark_read(db, user.id, notification_id)
    return {"marked": marked, "unread": notifications.unread_count(db, user.id)}


@router.post("/notifications/read-all")
def read_all_notices(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    marked = notifications.mark_read(db, user.id, None)
    return {"marked": marked, "unread": 0}
