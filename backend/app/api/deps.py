"""Shared dependencies: database session, current user, role guards."""
import uuid

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models import Role, StudentProfile, User, UserStatus
from app.services import ai_progress
from app.services.faculty_scope import find_student

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account not found")
    if user.status is not UserStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account is {user.status.value.lower()}",
        )
    ai_progress.bind_actor(str(user.id))
    return user


def require_roles(*roles: Role):
    """Guard a route so only the listed roles can call it."""

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            allowed = " or ".join(r.value.lower() for r in roles)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"This action is only available to {allowed} accounts",
            )
        return user

    return dependency


require_faculty = require_roles(Role.FACULTY)
require_student = require_roles(Role.STUDENT)
require_admin = require_roles(Role.ADMIN)


def require_assigned_student(
    student_id: uuid.UUID,
    request: Request,
    faculty: User = Depends(require_faculty),
    db: Session = Depends(get_db),
) -> StudentProfile:
    """Default-deny: an unrelated ID and a nonexistent ID look the same."""
    return assigned_student_or_404(db, faculty.id, student_id, lock=request.method not in ("GET", "HEAD"))


def assigned_student_or_404(db: Session, faculty_id: uuid.UUID, student_id: uuid.UUID, *, lock: bool = False) -> StudentProfile:
    profile = find_student(db, faculty_id, student_id, lock=lock)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found in your roster")
    return profile
