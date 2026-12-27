"""Every API route in one place."""
from fastapi import APIRouter

from app.api.routes import (
    admin, agents, analysis, auth, catalog, faculty, feedback, health, imports, rag, reports, search, student, study, teaching, classrooms,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(catalog.router)
api_router.include_router(student.router)
api_router.include_router(faculty.router)
api_router.include_router(imports.router)
api_router.include_router(analysis.router)
api_router.include_router(study.router)
api_router.include_router(reports.router)
api_router.include_router(teaching.router)
api_router.include_router(feedback.router)
api_router.include_router(classrooms.router)
api_router.include_router(agents.router)
api_router.include_router(rag.router)
api_router.include_router(admin.router)
api_router.include_router(search.router)
