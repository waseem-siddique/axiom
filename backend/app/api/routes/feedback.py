"""Module 10 - feedback, data quality and the adaptive recommendations."""
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_faculty, require_student, require_assigned_student
from app.db.session import get_db
from app.models import StudentProfile, User
from app.schemas.reports import FeedbackIn
from app.services import academics, adaptive, data_quality
from app.services import feedback as feedback_service
from app.services.adaptive import AdaptiveError
from app.services.data_quality import QualityError
from app.services.feedback import FeedbackError

router = APIRouter(tags=["feedback"])


def _bad(error: Exception) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


def _term(db: Session, student_id: uuid.UUID | None = None) -> str:
    profile = db.get(StudentProfile, student_id) if student_id is not None else None
    term = academics.current_term(db, profile.semester if profile else None)
    if term is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="No academic term is set up yet"
        )
    return term.name


# --------------------------------------------------------------------------- #
# Feedback
# --------------------------------------------------------------------------- #
@router.post("/student/feedback")
def give_feedback(
    body: FeedbackIn,
    user: User = Depends(require_student),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return feedback_service.submit(
            db,
            user_id=user.id,
            rating=body.rating,
            comment=body.comment,
            plan_id=body.plan_id,
            report_id=body.report_id,
        )
    except FeedbackError as error:
        raise _bad(error) from None


@router.get("/student/feedback")
def my_feedback(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> dict:
    return feedback_service.for_student(db, user.id)


@router.get("/faculty/feedback")
def all_feedback(
    user: User = Depends(require_faculty), db: Session = Depends(get_db)
) -> dict:
    return feedback_service.all_for_faculty(db, user.id)


@router.get("/faculty/students/{student_id}/feedback", dependencies=[Depends(require_assigned_student)])
def student_feedback(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    return feedback_service.for_student(db, student_id)


# --------------------------------------------------------------------------- #
# Data quality
# --------------------------------------------------------------------------- #
@router.get("/faculty/quality")
def list_issues(
    resolved: bool | None = None,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    return data_quality.list_issues(db, faculty_id=user.id, resolved=resolved)


@router.post("/faculty/quality/scan")
def scan(
    user: User = Depends(require_faculty), db: Session = Depends(get_db)
) -> dict:
    return data_quality.scan(db, _term(db), faculty_id=user.id)


@router.post("/faculty/quality/{issue_id}/resolve")
def resolve_issue(
    issue_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return data_quality.resolve(db, issue_id, actor_id=user.id)
    except QualityError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from None


@router.post("/faculty/quality/resolve-all")
def resolve_all(
    user: User = Depends(require_faculty), db: Session = Depends(get_db)
) -> dict:
    return {"resolved": data_quality.resolve_all(db, actor_id=user.id)}


# --------------------------------------------------------------------------- #
# Adaptive recommendations
# --------------------------------------------------------------------------- #
@router.get("/student/recommendations")
def my_recommendations(
    user: User = Depends(require_student), db: Session = Depends(get_db)
) -> dict:
    try:
        return adaptive.recommendation(db, user.id, _term(db, user.id))
    except AdaptiveError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None


@router.get("/faculty/students/{student_id}/recommendations", dependencies=[Depends(require_assigned_student)])
def student_recommendations(
    student_id: uuid.UUID,
    _: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return adaptive.recommendation(db, student_id, _term(db, student_id))
    except AdaptiveError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None


@router.post("/faculty/students/{student_id}/recommendations/apply", dependencies=[Depends(require_assigned_student)])
def apply_recommendation(
    student_id: uuid.UUID,
    user: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> dict:
    if db.get(StudentProfile, student_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")
    try:
        return adaptive.apply(db, student_id, _term(db, student_id), actor_id=user.id)
    except AdaptiveError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except ValueError as error:
        raise _bad(error) from None


@router.post("/student/recommendations/apply")
def apply_my_recommendation(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict:
    """A student can rebuild their own week from the same evidence."""
    if db.get(StudentProfile, user.id) is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Only a student account can do this"
        )
    try:
        return adaptive.apply(db, user.id, _term(db, user.id), actor_id=user.id)
    except AdaptiveError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from None
    except ValueError as error:
        raise _bad(error) from None
