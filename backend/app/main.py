"""AXIOM API entrypoint. Run with: uvicorn app.main:app --reload"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.core.config import get_settings, validate_runtime_security
from app.core.logging import RequestIDMiddleware, configure_logging
from app.db.init_db import init_db
from app.db.session import get_db
from app.services import planner
from app.services import scheduler

settings = get_settings()
configure_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    validate_runtime_security(settings)
    init_db()
    scheduler.start_scheduler(settings)
    try:
        yield
    finally:
        scheduler.stop_scheduler()


app = FastAPI(
    title=settings.app_name,
    description="AI-powered academic intervention planning and student success platform.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(RequestIDMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {"service": settings.app_name, "docs": "/docs", "health": "/api/health"}


@app.get("/health", include_in_schema=False)
@app.get("/healthz", include_in_schema=False)
@app.get("/livez", include_in_schema=False)
def live() -> dict:
    return {"status": "ok", "service": settings.app_name}


@app.get("/readyz", include_in_schema=False)
def ready(db: Session = Depends(get_db)) -> dict:
    try:
        from app.agents import agent_status
        from app.services import rag

        db.execute(text("SELECT 1"))
        engine = planner.engine_info(settings)
        agent = agent_status(settings)
        rag_info = rag.stats(db, settings=settings)
        return {
            "status": "ok",
            "database": "ok",
            "plan_engine": engine["mode"],
            "agent_mode": agent["mode"],
            "agent_reason": agent["reason"],
            "rag_chunks": rag_info["total_chunks"],
            "embedding_mode": rag_info["embedding_mode"],
        }
    except Exception as exc:  # noqa: BLE001 - readiness reports dependency failure
        raise HTTPException(status_code=503, detail={"status": "unready", "database": "unreachable"}) from exc
