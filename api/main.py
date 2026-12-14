"""AEGIS web API and static host of the React interface (docs/05_UI_REDESIGN.md §3, docs/API.md).

Start (local only, decision D-037/D-040):
    .venv\\Scripts\\python -m uvicorn api.main:app --host 127.0.0.1 --port 8501

Rules (05_UI_REDESIGN §2-3):
- thin layer: every endpoint calls an existing ``aegis`` function; no business logic here;
- answers are JSON; errors are ``{"detail": "<plain message>"}`` and never contain a traceback
  (the technical detail goes to the server log only);
- the built interface ``web/dist`` is served at "/" with a single-page-app fallback;
- only requests addressed to this PC (localhost / 127.0.0.1) are accepted.

Batch B1 endpoints: GET /api/health, GET /api/runs, GET /api/runs/{run_id}.
SRS: FR-UI-01 (start page / last check), FR-UI-05 (run list), NFR-02 (UI and CLI share the same
aegis functions), NFR-07 (local only).
"""
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Match

from aegis.version import AEGIS_VERSION
from api import API_VERSION
from api import views

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_DIST = PROJECT_ROOT / "web" / "dist"
# Host names accepted (local-only app, no login - NFR-07, D-037). "testserver" = FastAPI TestClient.
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "testserver"]
# Folders and file types that are files, never interface pages (a missing one is a 404).
STATIC_DIRS = {"assets", "logos"}
STATIC_SUFFIXES = {".js", ".mjs", ".css", ".map", ".png", ".jpg", ".jpeg", ".svg", ".ico", ".webp",
                   ".gif", ".woff", ".woff2", ".ttf", ".json", ".txt", ".webmanifest", ".html"}

# Windows can map .js to text/plain in the registry, which browsers refuse for module scripts.
for _type, _ext in (("text/javascript", ".js"), ("text/javascript", ".mjs"), ("text/css", ".css"),
                    ("image/svg+xml", ".svg"), ("font/woff2", ".woff2"), ("font/woff", ".woff"),
                    ("application/json", ".json"), ("image/png", ".png")):
    mimetypes.add_type(_type, _ext)

log = logging.getLogger("aegis.api")
if not log.handlers:
    _h = logging.StreamHandler()
    _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    log.addHandler(_h)
    log.setLevel(logging.INFO)

GENERIC_ERROR = ("Something went wrong on the server. Please try again. "
                 "The technical details are in the server window.")

NOT_BUILT_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>AEGIS</title>
<style>body{font-family:Segoe UI,Arial,sans-serif;background:#FAFAFA;color:#111;margin:0;
display:flex;min-height:100vh;align-items:center;justify-content:center}
.card{background:#fff;border:1px solid #EBEBEB;border-radius:16px;padding:32px 40px;max-width:560px}
h1{margin:0 0 12px;font-size:28px}code{background:#F2F2F2;padding:2px 6px;border-radius:6px}</style>
</head><body><div class="card"><h1>AEGIS</h1>
<p>The interface is not built yet &ndash; run <code>npm run build</code> in <code>web/</code>.</p>
<p>The classic interface is still available: double-click <code>run_app_classic.bat</code>.</p>
<p style="color:#5C5C5C">The API is running: <a href="/api/health">/api/health</a></p>
</div></body></html>"""

app = FastAPI(
    title="AEGIS API",
    version=API_VERSION,
    description="Thin local API over the AEGIS package. An alert is a possible issue, never a "
                "confirmed error: a person decides.",
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)


# --------------------------------------------------------------------------- errors
def _error(status: int, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message, **extra},
                        headers={"Cache-Control": "no-store"})


@app.middleware("http")
async def _guard(request: Request, call_next):
    """Any unexpected error -> 500 with a plain message; the traceback is logged, never returned."""
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001 - last line of defence
        log.exception("Unexpected error on %s %s", request.method, request.url.path)
        return _error(500, GENERIC_ERROR)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(StarletteHTTPException)
async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "The request could not be completed."
    if exc.status_code == 405:
        detail = "This action is not allowed on this address."
    return _error(exc.status_code, detail)


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = []
    for e in exc.errors():
        loc = [str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path")]
        fields.append({"field": ".".join(loc) or None, "message": str(e.get("msg", "Invalid value"))})
    return _error(422, "Some values are missing or not valid.", fields=fields)


@app.exception_handler(Exception)
async def _any_error(request: Request, exc: Exception) -> JSONResponse:
    log.exception("Unexpected error on %s %s", request.method, request.url.path)
    return _error(500, GENERIC_ERROR)


# --------------------------------------------------------------------------- helpers
def _run_dir(run_id: str) -> Path:
    """Folder of an existing run (aegis.context.run_dir_for, honours AEGIS_RUNS_DIR) or 404."""
    from aegis.config import ConfigError
    from aegis.context import run_dir_for
    from aegis.pipeline.runs import RUN_PREFIX

    if not run_id.startswith(RUN_PREFIX) or any(c in run_id for c in "/\\") or ".." in run_id:
        raise HTTPException(404, f"No check found with the ID {run_id}.")
    try:
        return run_dir_for(run_id)
    except FileNotFoundError:
        raise HTTPException(404, f"No check found with the ID {run_id}.") from None
    except ConfigError as exc:
        log.error("Settings problem while looking for %s: %s", run_id, exc)
        raise HTTPException(500, f"The AEGIS settings could not be read: {exc}") from None


# --------------------------------------------------------------------------- B1 endpoints
@app.get("/api/health", tags=["system"])
def health() -> dict:
    """The API is up (used by run_app.bat checks and the interface)."""
    return {"ok": True, "aegis_version": AEGIS_VERSION, "api_version": API_VERSION}


@app.get("/api/runs", tags=["runs"])
def get_runs() -> list[dict]:
    """All saved checks, newest first (aegis.pipeline.runs.list_runs; FR-UI-05)."""
    from aegis.pipeline.runs import list_runs

    return [views.run_list_row(r) for r in list_runs()]


@app.get("/api/runs/{run_id}", tags=["runs"])
def get_run(run_id: str) -> dict:
    """Summary of one check: identity, status, 6 steps, counts, evidence, frozen/evaluated, replays
    (aegis.pipeline.runs.load_run + run_summary; FR-UI-01, FR-UI-06)."""
    return views.run_detail(_run_dir(run_id))


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
               include_in_schema=False)
def api_not_found(rest: str, request: Request) -> JSONResponse:
    """Unknown /api address -> 404; known address with another method -> 405 (plain JSON)."""
    for route in app.routes:
        if route is not request.scope.get("route") and getattr(route, "path", "").startswith("/api/"):
            match, _ = route.matches(request.scope)
            if match == Match.PARTIAL:
                return _error(405, "This action is not allowed on this address.")
    return _error(404, f"There is no API address /api/{rest}.")


# --------------------------------------------------------------------------- React interface
def _dist() -> Path:
    return WEB_DIST


@app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(full_path: str):
    """Serve web/dist: real files as they are (assets/, logos/, ...), any other page address ->
    index.html (React Router decides). Placeholder page while the interface is not built."""
    dist = _dist()
    index = dist / "index.html"
    if not index.is_file():
        return HTMLResponse(NOT_BUILT_HTML, headers={"Cache-Control": "no-store"})
    root = dist.resolve()
    if full_path:
        candidate = (dist / full_path).resolve()
        inside = candidate == root or root in candidate.parents
        if inside and candidate.is_file():
            cache = ("public, max-age=31536000, immutable"
                     if candidate.parent.name == "assets" else "no-cache")
            return FileResponse(candidate, headers={"Cache-Control": cache})
        first = full_path.split("/", 1)[0]
        if not inside or first in STATIC_DIRS or Path(full_path).suffix.lower() in STATIC_SUFFIXES:
            return _error(404, "File not found.")  # a missing file (e.g. /assets/x.js), not a page
    return FileResponse(index, headers={"Cache-Control": "no-cache"})


__all__ = ["app", "PROJECT_ROOT", "WEB_DIST", "ALLOWED_HOSTS"]
