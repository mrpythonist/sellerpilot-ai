"""Health endpoints. No business data is returned here."""

import redis
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def liveness():
    return {"status": "ok"}


@router.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    database = "down"
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "down"
    redis_status = "not_configured"
    if settings.redis_url:
        try:
            client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2)
            client.ping()
            redis_status = "ok"
        except Exception:
            redis_status = "down"
    # Redis is required when it is configured, which is the case in
    # docker-compose and production. When it is not configured at all,
    # readiness is decided by the database alone and the field says so.
    ready = database == "ok" and redis_status in ("ok", "not_configured")
    status_code = 200 if ready else 503
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=status_code,
        content={"status": "ready" if ready else "not_ready", "database": database, "redis": redis_status},
    )
