"""AEGIS web API and static host of the React interface (docs/05_UI_REDESIGN.md §3, docs/API.md).

Start (local only, decision D-037/D-040):
    .venv\\Scripts\\python -m uvicorn api.main:app --host 127.0.0.1 --port 8501

Rules (05_UI_REDESIGN §2-3):
- thin layer: every endpoint calls an existing ``aegis`` function; no business logic here;
- answers are JSON; errors are ``{"detail": "<plain message>"}`` and never contain a traceback
  (the technical detail goes to the server log only);
- the built interface ``web/dist`` is served at "/" with a single-page-app fallback;
- only requests addressed to this PC (localhost / 127.0.0.1) are accepted.

Endpoints: B1 GET /api/health, GET /api/runs, GET /api/runs/{run_id};
B2 POST /api/runs, GET /api/jobs, GET /api/jobs/{job_id}, GET /api/datasets, GET /api/profiles.
SRS: FR-UI-01 (start page / last check), FR-UI-05 (run list), NFR-02 (UI and CLI share the same
aegis functions), NFR-07 (local only).
"""
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.routing import Match

from aegis.version import AEGIS_VERSION
from api import API_VERSION
from api import jobs, views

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


PLAIN_VALIDATION = {
    "string_type": "Please give a text value.",
    "missing": "This value is required.",
    "model_attributes_type": "The request must be a JSON object.",
    "dict_type": "The request must be a JSON object.",
}


@app.exception_handler(RequestValidationError)
async def _validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    fields = []
    for e in exc.errors():
        if e.get("type") == "json_invalid":
            fields.append({"field": None, "message": "The request is not valid JSON."})
            continue
        loc = [str(x) for x in e.get("loc", ()) if x not in ("body", "query", "path")]
        msg = PLAIN_VALIDATION.get(str(e.get("type")), str(e.get("msg", "This value is not valid.")))
        fields.append({"field": ".".join(loc) or None, "message": msg})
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


# --------------------------------------------------------------------------- B2 endpoints
class StartRunBody(BaseModel):
    """Body of POST /api/runs. Defaults let the API answer with its own plain field messages."""

    dataset: str = ""
    run_by: str = ""
    profile_version: Optional[str] = None


def _settings_error(exc: Exception) -> HTTPException:
    log.error("Settings problem: %s", exc)
    return HTTPException(500, f"The AEGIS settings could not be read: {exc}")


@app.post("/api/runs", status_code=202, tags=["runs"])
def start_run(body: StartRunBody) -> JSONResponse:
    """Start a check (FR-UI-01): aegis.pipeline.runner.run(RunRequest(dataset, run_by, profile_path))
    in the background; answers at once with a job id to poll (GET /api/jobs/{job_id})."""
    from aegis.config import ConfigError, load_app_settings, load_profile
    from aegis.context import default_profile_path
    from aegis.models import RunRequest

    try:
        app_settings = load_app_settings()
    except ConfigError as exc:
        raise _settings_error(exc) from None
    dataset = (body.dataset or "").strip()
    run_by = (body.run_by or "").strip()
    fields: list[dict] = []
    if dataset not in app_settings.datasets:
        fields.append({"field": "dataset", "message": "Please choose the data to check: "
                       + " or ".join(app_settings.datasets) + "."})
    elif not app_settings.dataset_file(dataset).is_file():
        fields.append({"field": "dataset", "message": "The data file for this choice was not found: "
                       + app_settings.datasets[dataset].file})
    if not run_by:
        fields.append({"field": "run_by", "message": "Please type your name or ID."})
    profile_path: Optional[str] = None
    if body.profile_version:
        from aegis.governance.change import profile_versions

        try:
            versions = profile_versions()
        except Exception as exc:  # noqa: BLE001
            raise _settings_error(exc) from None
        hits = [v for v in versions if v.get("valid") and str(v.get("version")) == body.profile_version]
        hits.sort(key=lambda v: not v.get("active"))  # the active file first if several
        if hits:
            profile_path = hits[0]["path"]
        else:
            fields.append({"field": "profile_version",
                           "message": f"There is no valid settings version {body.profile_version}."})
    if fields:
        return _error(422, "Some values are missing or not valid.", fields=fields)
    try:
        prof = load_profile(profile_path or default_profile_path(app_settings))
    except ConfigError as exc:
        raise _settings_error(exc) from None
    if jobs.registry.running() is not None:
        return _error(409, "A check is already running. Please wait until it has finished.")
    request = RunRequest(dataset=dataset, run_by=run_by, profile_path=profile_path)
    try:
        job = jobs.registry.start_run(request, runs_root=app_settings.runs_path,
                                      tz=prof.review.timezone)
    except jobs.JobBusy:
        return _error(409, "A check is already running. Please wait until it has finished.")
    return JSONResponse(status_code=202, headers={"Cache-Control": "no-store"},
                        content={"job_id": job.job_id, "run_id": job.find_run_id(),
                                 "status": job.status})


@app.get("/api/jobs", tags=["jobs"])
def get_jobs() -> list[dict]:
    """Jobs started since the server started, newest first (e.g. to find a running check again
    after the page was reloaded)."""
    out = [j.view() for j in jobs.registry.all()]
    return sorted(out, key=lambda j: j["created_at"] or "", reverse=True)


@app.get("/api/jobs/{job_id}", tags=["jobs"])
def get_job(job_id: str) -> dict:
    """Progress of a job: status, run ID (as soon as the run folder exists), the 6 steps read from
    the execution log as it grows (FR-EVD-12), and the RunResult when finished. Poll-safe."""
    job = jobs.registry.get(job_id)
    if job is None:
        raise HTTPException(404, "This job is not known. It may belong to an earlier start of the "
                                 "application; the check itself is in the list of past checks.")
    return job.view()


@app.get("/api/datasets", tags=["settings"])
def get_datasets() -> list[dict]:
    """The data that can be checked (reference = Original data, test = Practice data), from the
    dataset meta files and the active profile (FR-LOAD; no error information, ever)."""
    from aegis.config import ConfigError, load_app_settings, load_profile
    from aegis.context import default_profile_path

    try:
        app_settings = load_app_settings()
        prof = load_profile(default_profile_path(app_settings))
    except ConfigError as exc:
        raise _settings_error(exc) from None
    return [views.dataset_info(key, app_settings, prof) for key in app_settings.datasets]


@app.get("/api/profiles", tags=["settings"])
def get_profiles() -> dict:
    """Active settings version and all versions in config/ (aegis.governance.change.active_profile,
    profile_versions; FR-GOV-03)."""
    from aegis.governance.change import active_profile, profile_versions

    try:
        active = active_profile()
        versions = profile_versions()
    except Exception as exc:  # noqa: BLE001
        raise _settings_error(exc) from None
    return views.json_safe({"active": active, "versions": versions})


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
