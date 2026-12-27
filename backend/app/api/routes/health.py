from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.services import planner

router = APIRouter(tags=["health"])


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:  # noqa: BLE001 - health check reports, it does not fail the app
        database = "unreachable"
    engine = planner.engine_info(get_settings())
    return {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "service": "AXIOM API",
        "plan_engine": engine["mode"],
        "plan_model": engine["model"],
    }
