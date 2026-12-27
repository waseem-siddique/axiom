"""Request/response bodies for authentication."""
from typing import Literal
from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    # "STUDENT" or "FACULTY" when the sign-in page is the student or the faculty
    # one. The server refuses the other role, so the two doors stay separate.
    portal: str | None = None


class FacultySignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    department_code: str = Field(min_length=2, max_length=16)
    profession: Literal["Asst. Prof", "Prof", "Lecturer"]


class StudentSignupRequest(BaseModel):
    classroom_code: str = Field(min_length=8, max_length=8)
    roll_number: str = Field(min_length=1, max_length=24)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    status: str
    roll_number: str | None = None
    employee_code: str | None = None
    semester: int | None = None
    academic_year: str | None = None
    batch_year: int | None = None
    branch: str | None = None
    department_name: str | None = None
    designation: str | None = None
    # Legacy accounts may require a password update at the next sign-in.
    must_change_password: bool = False
    avatar_url: str | None = None
    mentor_name: str | None = None
    preferences: dict = Field(default_factory=dict)


class UserPreferencesIn(BaseModel):
    theme: Literal["auto", "light", "dark"] | None = None
    email_notifications: bool | None = None
    in_app_notices: bool | None = None
    digest_enabled: bool | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=8, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class MessageResponse(BaseModel):
    message: str
