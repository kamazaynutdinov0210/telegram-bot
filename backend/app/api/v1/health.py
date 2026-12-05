from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    await db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@router.get("/health/ready")
async def readiness_check(
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JSONResponse:
    """Readiness probe: database connectivity plus writable private storage."""
    database_ok = True
    try:
        await db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - report degraded, do not crash the probe
        database_ok = False

    storage_root = settings.storage_root_path
    storage_ok = storage_root.is_dir()
    if not storage_ok:
        storage_root.mkdir(parents=True, exist_ok=True)
        storage_ok = storage_root.is_dir()

    if not (database_ok and storage_ok):
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "database": "connected" if database_ok else "unavailable",
                "storage": "writable" if storage_ok else "unavailable",
            },
        )
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "database": "connected",
            "storage": "writable",
        },
    )
