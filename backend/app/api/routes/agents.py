"""AI agent runtime endpoints: status, execution, trace inspection, replay, and feedback."""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents import runtime
from app.api.deps import get_current_user
from app.core.rate_limit import rate_limit_agent
from app.db.session import get_db
from app.models import User

router = APIRouter(prefix="/agent", tags=["agent"])


class AgentRunIn(BaseModel):
    specialist: str = Field(default="supervisor", min_length=2, max_length=40)
    goal: str = Field(default="", max_length=2000)
    classroom_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    confirm_mutations: bool = False


class AgentReplayIn(BaseModel):
    confirm_mutations: bool = False


class AgentFeedbackIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


@router.get("/status")
def status_info() -> dict:
    return runtime.agent_status()


@router.post("/runs", status_code=201, dependencies=[Depends(rate_limit_agent)])
def create_run(
    body: AgentRunIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return runtime.run_agent(
            db,
            actor=user,
            specialist=body.specialist,
            goal=body.goal,
            classroom_id=body.classroom_id,
            student_id=body.student_id,
            confirm_mutations=body.confirm_mutations,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from None


@router.get("/runs")
def list_runs(
    classroom_id: uuid.UUID | None = Query(default=None),
    specialist: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rows = runtime.list_runs(
        db, actor=user, classroom_id=classroom_id, specialist=specialist, limit=limit
    )
    return {"count": len(rows), "runs": rows}


@router.get("/runs/{run_id}")
def read_run(
    run_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return runtime.get_run_detail(db, actor=user, run_id=run_id)
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None


@router.post("/runs/{run_id}/replay", status_code=201, dependencies=[Depends(rate_limit_agent)])
def replay_run(
    run_id: uuid.UUID,
    body: AgentReplayIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return runtime.replay_run(
            db,
            actor=user,
            run_id=run_id,
            confirm_mutations=body.confirm_mutations if body else False,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from None
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None


@router.post("/runs/{run_id}/feedback", status_code=201)
def rate_run(
    run_id: uuid.UUID,
    body: AgentFeedbackIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        return runtime.add_feedback(
            db, actor=user, run_id=run_id, rating=body.rating, comment=body.comment
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from None
