"""Integration check for a newly initialized AXIOM database.

Run after `docker compose up -d db` and `uvicorn app.main:app --reload`:
    python scripts/fresh_database_test.py
"""
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models import (
    AcademicTerm, Classroom, Department, FacultyDirectoryEntry, FacultyProfile,
    Programme, StudentProfile, Subject, SyllabusTopic, User,
)
from app.models.rag import Document, DocumentChunk


with SessionLocal() as db:
    counts = {
        "users": db.scalar(select(func.count()).select_from(User)),
        "students": db.scalar(select(func.count()).select_from(StudentProfile)),
        "faculty_accounts": db.scalar(select(func.count()).select_from(FacultyProfile)),
        "faculty_directory": db.scalar(select(func.count()).select_from(FacultyDirectoryEntry)),
        "classrooms": db.scalar(select(func.count()).select_from(Classroom)),
        "subjects": db.scalar(select(func.count()).select_from(Subject)),
        "syllabus_topics": db.scalar(select(func.count()).select_from(SyllabusTopic)),
        "documents": db.scalar(select(func.count()).select_from(Document)),
        "chunks": db.scalar(select(func.count()).select_from(DocumentChunk)),
        "branches": db.scalar(select(func.count()).select_from(Programme)),
        "departments": db.scalar(select(func.count()).select_from(Department)),
        "semesters": db.scalar(select(func.count()).select_from(AcademicTerm)),
    }
    assert counts["users"] == counts["students"] == counts["faculty_accounts"] == 0, counts
    assert counts["faculty_directory"] == counts["classrooms"] == 0, counts
    assert counts["syllabus_topics"] == counts["documents"] == counts["chunks"] == 0, counts
    assert counts["branches"] == 8 and counts["subjects"] > 0, counts
    assert counts["semesters"] == 8, counts
    print("Clean AXIOM database is ready:")
    for name, count in counts.items():
        print(f"  {name}: {count}")
