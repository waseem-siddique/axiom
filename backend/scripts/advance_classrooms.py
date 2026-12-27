"""Advance classroom enrollments for terms whose ends_on date has passed."""
from app.db.session import SessionLocal
from app.services.classrooms import advance_closed_classrooms


def main() -> int:
    with SessionLocal() as db:
        result = advance_closed_classrooms(db)
    print(f"Closed {result['classrooms_closed']} classrooms; advanced {result['students_advanced']} student enrollments.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
