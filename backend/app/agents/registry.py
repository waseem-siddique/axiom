"""Tool registry with schema validation, scope guards, and mutation confirmation."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog, Classroom, ClassroomEnrollment, Role, StudentProfile, User
from app.services.classrooms import ClassroomScopeError, classroom_scope
from app.services.faculty_scope import find_student

ToolScope = Literal["self", "classroom", "faculty"]


class ToolExecutionError(RuntimeError):
    """Raised when a tool call violates scope, confirmation, or argument schema."""


@dataclass
class ToolContext:
    db: Session
    actor: User
    classroom_id: uuid.UUID | None = None
    student_id: uuid.UUID | None = None
    allow_mutations: bool = False
    observed_subject_codes: set[str] = field(default_factory=set)
    observed_topic_test: bool = False
    observed_unit_test: bool = False
    observed_citations: list[dict] = field(default_factory=list)

    def resolve_classroom(self, explicit_id: uuid.UUID | None = None, *, write: bool = False) -> Classroom:
        target_id = explicit_id or self.classroom_id
        if target_id is None:
            raise ToolExecutionError("A classroom_id is required for this tool.")
        try:
            return classroom_scope(self.db, self.actor.id, target_id, write=write)
        except ClassroomScopeError as exc:
            raise ToolExecutionError(str(exc)) from None

    def resolve_student(
        self,
        explicit_student_id: uuid.UUID | None = None,
        explicit_classroom_id: uuid.UUID | None = None,
        *,
        write: bool = False,
    ) -> tuple[uuid.UUID, Classroom | None]:
        target_student = explicit_student_id or self.student_id
        target_classroom_id = explicit_classroom_id or self.classroom_id

        if self.actor.role is Role.STUDENT:
            if target_student is not None and target_student != self.actor.id:
                raise ToolExecutionError("Students may only access their own records.")
            target_student = self.actor.id
            classroom = None
            if target_classroom_id is not None:
                classroom = self.resolve_classroom(target_classroom_id, write=False)
            return target_student, classroom

        if self.actor.role.value == "ADMIN":
            if target_student is None:
                raise ToolExecutionError("A student_id is required for this tool.")
            if self.db.get(StudentProfile, target_student) is None:
                raise ToolExecutionError("Student not found.")
            classroom = self.db.get(Classroom, target_classroom_id) if target_classroom_id else None
            return target_student, classroom

        if target_student is None:
            raise ToolExecutionError("A student_id is required for this tool.")

        classroom = None
        if target_classroom_id is not None:
            classroom = self.resolve_classroom(target_classroom_id, write=write)
            if self.db.get(ClassroomEnrollment, (classroom.id, target_student)) is None:
                raise ToolExecutionError("Student is not enrolled in this classroom.")
            return target_student, classroom

        # Fallback: mentor claim or any classroom owned by this faculty member.
        if find_student(self.db, self.actor.id, target_student) is not None:
            return target_student, None
        enrolled = self.db.scalar(
            select(ClassroomEnrollment.classroom_id)
            .join(Classroom, Classroom.id == ClassroomEnrollment.classroom_id)
            .where(
                Classroom.owner_id == self.actor.id,
                ClassroomEnrollment.student_id == target_student,
            )
            .limit(1)
        )
        if enrolled is None:
            raise ToolExecutionError("Student not found in your classroom or roster scope.")
        return target_student, self.db.get(Classroom, enrolled)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_schema: type[BaseModel]
    read_only: bool
    scope: ToolScope
    handler: Callable[[ToolContext, BaseModel], dict[str, Any]]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec | None:
        return self._tools.get(name)

    def list_specs(self, allowlist: tuple[str, ...] | list[str] | None = None) -> list[ToolSpec]:
        if allowlist is None:
            return list(self._tools.values())
        return [self._tools[name] for name in allowlist if name in self._tools]

    def prompt_schema(self, allowlist: tuple[str, ...] | list[str]) -> list[dict[str, Any]]:
        out = []
        for spec in self.list_specs(allowlist):
            out.append({
                "name": spec.name,
                "description": spec.description,
                "read_only": spec.read_only,
                "scope": spec.scope,
                "parameters": spec.args_schema.model_json_schema(),
            })
        return out

    def execute(
        self,
        name: str,
        raw_args: dict[str, Any],
        ctx: ToolContext,
        allowlist: tuple[str, ...] | list[str],
    ) -> dict[str, Any]:
        if name not in allowlist:
            raise ToolExecutionError(f"Tool '{name}' is not in this specialist's allowlist.")
        spec = self._tools.get(name)
        if spec is None:
            raise ToolExecutionError(f"Unknown tool '{name}'.")
        try:
            parsed = spec.args_schema.model_validate(raw_args or {})
        except ValidationError as exc:
            raise ToolExecutionError(f"Invalid arguments for '{name}': {exc.errors()[0]['msg']}") from None

        if spec.scope == "faculty" and ctx.actor.role.value not in ("FACULTY", "ADMIN"):
            raise ToolExecutionError(f"Tool '{name}' requires faculty scope.")
        if spec.scope == "classroom" and ctx.actor.role is Role.STUDENT and not spec.read_only:
            # Students can mutate only their own tasks/week when explicitly permitted.
            if name not in {"create_study_week", "recover_tasks"}:
                raise ToolExecutionError(f"Tool '{name}' requires classroom faculty write access.")

        if not spec.read_only:
            if not getattr(parsed, "confirm", False):
                raise ToolExecutionError(
                    f"Mutating tool '{name}' requires confirm=true."
                )
            if not ctx.allow_mutations:
                raise ToolExecutionError(
                    f"Mutating tool '{name}' was blocked because confirm_mutations is false for this run."
                )

        result = spec.handler(ctx, parsed)
        if not spec.read_only:
            entity_id = None
            for key in ("plan_id", "week_id", "report_id", "note_id", "classroom_id", "student_id"):
                val = result.get(key) if isinstance(result, dict) else None
                if val:
                    try:
                        entity_id = uuid.UUID(str(val))
                        break
                    except ValueError:
                        pass
            ctx.db.add(AuditLog(
                actor_id=ctx.actor.id,
                action=f"AGENT_{name.upper()}",
                entity_type="agent_tool",
                entity_id=entity_id,
                meta={
                    "tool": name,
                    "classroom_id": str(ctx.classroom_id) if ctx.classroom_id else None,
                    "student_id": str(ctx.student_id) if ctx.student_id else None,
                },
            ))
            ctx.db.commit()
        return result
