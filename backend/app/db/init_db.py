"""Run migrations and install the academic catalogue without creating demo accounts."""
import logging
from pathlib import Path
from datetime import date

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from app.db.campus import install_catalogue
from app.db.migrations import ensure_schema
from app.db.session import SessionLocal
from app.models import AcademicTerm

logger = logging.getLogger("axiom.db")

BACKEND_DIR = Path(__file__).resolve().parents[2]


def run_migrations() -> None:
    """Apply pending Alembic migrations cleanly against the configured database."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def init_db() -> None:
    run_migrations()
    with SessionLocal() as db:
        ensure_schema(db)
        install_catalogue(db)
        today = date.today()
        start_year = today.year if today.month >= 7 else today.year - 1
        academic_year = f"{start_year}-{str(start_year + 1)[-2:]}"
        active_semester = 1 if 7 <= today.month <= 11 else 2
        for semester in range(1, 9):
            name = f"{academic_year} Semester {semester}"
            if db.scalar(select(AcademicTerm.id).where(AcademicTerm.name == name)) is None:
                db.add(AcademicTerm(
                    name=name,
                    academic_year=academic_year,
                    semester_number=semester,
                    is_current=(semester == active_semester),
                ))
        db.commit()
        logger.info("Academic catalogue installed; no student/faculty accounts were seeded")
