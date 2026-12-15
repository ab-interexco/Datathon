"""Storage status endpoint (V2, decision D-083): GET /api/persistence/status (permission storage.status,
administrators only). Never shows the connection string."""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from api import persist

router = APIRouter()


@router.get("/api/persistence/status", tags=["persistence"])
def get_persistence_status():
    """{enabled, restored, last_sync_at, files, bytes, restored_at_start, uploaded_since_start, last_error}.
    enabled=false when DATABASE_URL is not set (the team PC): files stay on this disk only."""
    return JSONResponse(content=persist.status(), headers={"Cache-Control": "no-store"})


__all__ = ["router"]
