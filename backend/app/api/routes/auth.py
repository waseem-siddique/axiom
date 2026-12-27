"""Module 1 - login, token refresh, logout, profile and password change."""
import uuid
import base64
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, UploadFile, File, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_auth
from app.core.security import (
    create_access_token, hash_password, hash_refresh_token, new_refresh_token, verify_password,
)
from app.db.session import get_db
from app.models import (
    AuthSession, Classroom, ClassroomEnrollment, Department, FacultyProfile,
    Role, StudentProfile, User, UserStatus,
)
from app.schemas.auth import (
    ChangePasswordRequest, FacultySignupRequest, LoginRequest, MessageResponse,
    StudentSignupRequest, TokenResponse, UserOut, UserPreferencesIn,
)

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()

COOKIE_PATH = "/api/auth"


DEFAULT_PREFS = {
    "theme": "auto",
    "email_notifications": True,
    "in_app_notices": True,
    "digest_enabled": True,
}


def _merged_prefs(raw: dict | None) -> dict:
    merged = dict(DEFAULT_PREFS)
    if isinstance(raw, dict):
        for key in DEFAULT_PREFS:
            if key in raw:
                merged[key] = raw[key]
    return merged


def user_out(db: Session, user: User) -> UserOut:
    student = db.get(StudentProfile, user.id)
    faculty = user.faculty_profile
    department = student.programme.department if student else (faculty.department if faculty else None)
    mentor = db.get(User, student.mentor_id) if student and student.mentor_id else None
    return UserOut(
        id=str(user.id),
        email=user.email,
        full_name=user.full_name,
        role=user.role.value,
        status=user.status.value,
        roll_number=student.roll_number if student else None,
        employee_code=faculty.employee_code if faculty else None,
        semester=student.semester if student else None,
        academic_year=student.academic_year if student else None,
        batch_year=student.batch_year if student else None,
        branch=department.code if department else None,
        department_name=department.name if department else None,
        designation=faculty.designation if faculty else None,
        must_change_password=bool(user.must_change_password),
        avatar_url="/api/auth/avatar" if user.avatar_path else None,
        mentor_name=mentor.full_name if mentor else None,
        preferences=_merged_prefs(user.preferences),
    )


def _issue_refresh_session(db: Session, user: User, request: Request) -> str:
    token = new_refresh_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_refresh_token(token),
            expires_at=datetime.now(timezone.utc)
            + timedelta(days=settings.refresh_token_expire_days),
            user_agent=(request.headers.get("user-agent") or "")[:255] or None,
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return token


def _set_refresh_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=token,
        max_age=settings.refresh_token_expire_days * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path=COOKIE_PATH,
    )


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect email or password"
        )
    if user.status is not UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is {user.status.value.lower()}. Contact your department office.",
        )

    portal = (payload.portal or "").strip().upper()
    if portal in ("STUDENT", "FACULTY", "ADMIN") and user.role.value != portal:
        other = user.role.value.lower()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"This is the {portal.lower()} sign-in. This account is a {other} account, "
                f"so use the {other} sign-in page."
            ),
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()

    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    _set_refresh_cookie(response, _issue_refresh_session(db, user, request))
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_out(db, user))


@router.post("/signup/faculty", response_model=TokenResponse, status_code=201, dependencies=[Depends(rate_limit_auth)])
def signup_faculty(
    payload: FacultySignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    email = payload.email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise HTTPException(status_code=409, detail="An account already uses this email")
    department = db.scalar(select(Department).where(Department.code == payload.department_code.strip().upper()))
    if department is None:
        raise HTTPException(status_code=400, detail="Choose a department from the AXIOM catalogue")

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=Role.FACULTY,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    db.flush()
    db.add(FacultyProfile(
        user_id=user.id,
        employee_code=f"AX-{secrets.token_hex(6).upper()}",
        department_id=department.id,
        designation=payload.profession,
    ))
    db.commit()
    db.refresh(user)
    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    _set_refresh_cookie(response, _issue_refresh_session(db, user, request))
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_out(db, user))


@router.get("/student-roster", dependencies=[Depends(rate_limit_auth)])
def student_roster(
    classroom_code: str = Query(min_length=8, max_length=8),
    db: Session = Depends(get_db),
) -> dict:
    code = classroom_code.strip().upper()
    classroom = db.scalar(select(Classroom).where(
        Classroom.join_code == code,
        Classroom.join_code_active.is_(True),
        Classroom.archived_at.is_(None),
    ))
    if classroom is None:
        raise HTTPException(status_code=404, detail="That classroom code is inactive or not recognized")
    rows = db.execute(
        select(StudentProfile.roll_number, User.full_name)
        .join(User, User.id == StudentProfile.user_id)
        .join(ClassroomEnrollment, ClassroomEnrollment.student_id == StudentProfile.user_id)
        .where(
            ClassroomEnrollment.classroom_id == classroom.id,
            User.role == Role.STUDENT,
            User.status == UserStatus.PENDING,
        )
        .order_by(StudentProfile.roll_number)
    ).all()
    return {"students": [{"roll_number": roll, "full_name": name} for roll, name in rows]}


@router.post("/signup/student", response_model=TokenResponse, status_code=201, dependencies=[Depends(rate_limit_auth)])
def signup_student(
    payload: StudentSignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    code = payload.classroom_code.strip().upper()
    roll = payload.roll_number.strip().upper()
    email = str(payload.email).lower().strip()
    classroom = db.scalar(select(Classroom).where(
        Classroom.join_code == code,
        Classroom.join_code_active.is_(True),
        Classroom.archived_at.is_(None),
    ))
    if classroom is None:
        raise HTTPException(status_code=400, detail="That classroom code is inactive or not recognized")

    profile = db.scalar(select(StudentProfile).where(
        func.upper(StudentProfile.roll_number) == roll,
    ).with_for_update())
    if profile is None or db.get(ClassroomEnrollment, (classroom.id, profile.user_id)) is None:
        raise HTTPException(status_code=404, detail="That roll number is not on this classroom roster")
    user = db.get(User, profile.user_id)
    if user is None or user.role is not Role.STUDENT:
        raise HTTPException(status_code=404, detail="Student roster account was not found")
    if user.status is not UserStatus.PENDING:
        raise HTTPException(status_code=409, detail="This roster account has already been claimed; sign in instead")

    placeholder_email = user.email.lower().endswith("@unclaimed.axiom.local")
    if not placeholder_email and user.email.lower() != email:
        raise HTTPException(status_code=403, detail="Use the email listed for this student by faculty")
    existing = db.scalar(select(User.id).where(User.email == email, User.id != user.id))
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account already uses this email")

    user.email = email
    user.password_hash = hash_password(payload.password)
    user.status = UserStatus.ACTIVE
    profile.semester = classroom.semester
    profile.academic_year = classroom.academic_year
    db.commit()
    db.refresh(user)

    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    _set_refresh_cookie(response, _issue_refresh_session(db, user, request))
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_out(db, user))


@router.post("/refresh", response_model=TokenResponse, dependencies=[Depends(rate_limit_auth)])
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> TokenResponse:
    token = request.cookies.get(settings.refresh_cookie_name)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="No active session")

    session = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_refresh_token(token))
    )
    now = datetime.now(timezone.utc)
    if session is None or session.revoked_at is not None or session.expires_at <= now:
        response.delete_cookie(settings.refresh_cookie_name, path=COOKIE_PATH, secure=settings.cookie_secure, samesite="lax")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")

    user = db.get(User, session.user_id)
    if user is None or user.status is not UserStatus.ACTIVE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session no longer valid")

    # Rotate: the old refresh token stops working as soon as it is used.
    session.revoked_at = now
    db.commit()
    _set_refresh_cookie(response, _issue_refresh_session(db, user, request))
    access_token, expires_in = create_access_token(user_id=user.id, role=user.role.value)
    return TokenResponse(access_token=access_token, expires_in=expires_in, user=user_out(db, user))


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> MessageResponse:
    token = request.cookies.get(settings.refresh_cookie_name)
    if token:
        session = db.scalar(
            select(AuthSession).where(AuthSession.token_hash == hash_refresh_token(token))
        )
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie(settings.refresh_cookie_name, path=COOKIE_PATH, secure=settings.cookie_secure, samesite="lax")
    return MessageResponse(message="Signed out")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> UserOut:
    return user_out(db, user)


AVATAR_DIR = Path(__file__).resolve().parents[2] / "storage" / "avatars"
AVATAR_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
AVATAR_MAX_BYTES = 2 * 1024 * 1024


@router.put("/avatar")
async def upload_avatar(file: UploadFile = File(...), user: User = Depends(get_current_user),
                        db: Session = Depends(get_db)) -> dict:
    if file.content_type not in AVATAR_TYPES:
        raise HTTPException(status_code=415, detail="Use a PNG, JPEG, or WebP image.")
    content = await file.read(AVATAR_MAX_BYTES + 1)
    if not content or len(content) > AVATAR_MAX_BYTES:
        raise HTTPException(status_code=413, detail="Avatar must be between 1 byte and 2 MB.")
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    path = AVATAR_DIR / f"{user.id}{AVATAR_TYPES[file.content_type]}"
    path.write_bytes(content)
    user.avatar_path = str(path)
    user.avatar_content_type = file.content_type
    user.avatar_size = len(content)
    db.commit()
    return {"avatar_url": "/api/auth/avatar", "content_type": file.content_type}


@router.get("/avatar")
def get_avatar(user: User = Depends(get_current_user)) -> dict:
    if not user.avatar_path or not Path(user.avatar_path).is_file():
        raise HTTPException(status_code=404, detail="No avatar uploaded")
    content = Path(user.avatar_path).read_bytes()
    return {"content_type": user.avatar_content_type,
            "data": base64.b64encode(content).decode("ascii")}


@router.put("/preferences", response_model=UserOut)
def update_preferences(
    payload: UserPreferencesIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    merged = _merged_prefs(user.preferences)
    for field in ("theme", "email_notifications", "in_app_notices", "digest_enabled"):
        val = getattr(payload, field)
        if val is not None:
            merged[field] = val
    user.preferences = merged
    db.commit()
    db.refresh(user)
    return user_out(db, user)


@router.post("/change-password", response_model=MessageResponse, dependencies=[Depends(rate_limit_auth)])
def change_password(
    payload: ChangePasswordRequest,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    if not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if payload.current_password == payload.new_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current one",
        )
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    now = datetime.now(timezone.utc)
    sessions = db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)
        )
    ).all()
    for session in sessions:
        session.revoked_at = now
    db.commit()
    response.delete_cookie(settings.refresh_cookie_name, path=COOKIE_PATH, secure=settings.cookie_secure, samesite="lax")
    return MessageResponse(message="Password updated. Please sign in again.")
