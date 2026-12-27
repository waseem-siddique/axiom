"""Install the source-backed campus catalogue without changing existing records."""
from pathlib import Path
from urllib.parse import urldefrag
import json

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.seed import _seed_subjects, ensure_assessment_schemes
from app.models import CurriculumSource, Department, Programme, Subject


def install_catalogue(db: Session) -> None:
    """Safe on a fresh database, on Phase 5, or on every later restart."""
    db.execute(text('SELECT pg_advisory_xact_lock(671349128)'))
    campus = json.loads((Path(__file__).parent / 'data' / 'campus.json').read_text(encoding='utf-8'))
    for entry in campus:
        dept = db.scalar(select(Department).where(Department.code == entry['department_code']))
        if dept is None:
            dept = Department(code=entry['department_code'], name=entry['department_name'])
            db.add(dept)
            db.flush()
        if 'programme_code' not in entry:
            continue
        programme = db.scalar(select(Programme).where(Programme.code == entry['programme_code']))
        if programme is None:
            programme = Programme(code=entry['programme_code'], name='B.Tech ' + entry['branch_name'], department_id=dept.id)
            db.add(programme)
            db.flush()
        src = db.get(CurriculumSource, programme.id)
        if src is None:
            src = CurriculumSource(programme_id=programme.id)
            db.add(src)
        src.pdf_url = urldefrag(entry['syllabus_url']).url
        src.applicable_from = entry.get('applicable_from', '2023-24')
        known = set(db.scalars(select(Subject.subject_code).where(Subject.programme_id == programme.id)))
        subjects = entry.get('subjects')
        if subjects is None:
            if not known:
                _seed_subjects(db, programme, include_syllabus=False)
        else:
            _seed_subjects(
                db,
                programme,
                [subject for subject in subjects if subject['code'] not in known],
                src.pdf_url,
                include_syllabus=False,
            )
    ensure_assessment_schemes(db)
    db.commit()
