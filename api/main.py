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
B2 POST /api/runs, GET /api/jobs, GET /api/jobs/{job_id}, GET /api/datasets, GET /api/profiles;
B3 GET /api/runs/{run_id}/alerts, /alerts.csv, /alerts/{alert_id};
B4 GET /api/review-rules, GET/POST /api/runs/{run_id}/reviews, GET .../alerts/{alert_id}/reviews,
POST /api/runs/{run_id}/close-review;
B5 GET /api/runs/{run_id}/evidence, POST .../verify, POST .../replay, GET .../files/{path},
GET .../evidence/{version}/download;
B6 practice (evaluation/freeze/evaluate), run list filters, reviewer timing test, monitoring,
settings, catalogue, changes.
SRS: FR-UI-01 (start page / last check), FR-UI-05 (run list), NFR-02 (UI and CLI share the same
aegis functions), NFR-07 (local only).
"""
from __future__ import annotations

import logging
import mimetypes
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import Match

from aegis.version import AEGIS_VERSION
from api import API_VERSION
from api import (alerts_view, evidence_view, identity, imports_view, jobs, llm_opinion, model_service,
                 more_view, practice_view, public_mode, review_view, views)
from api import accounts, accounts_api, approval_api  # V2 accounts and roles (D-076)
from api import persist, persist_api  # V2 folder persistence (D-083), off without DATABASE_URL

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


# --------------------------------------------------------------------------- errors
def _error(status: int, message: str, **extra: Any) -> JSONResponse:
    return JSONResponse(status_code=status, content={"detail": message, **extra},
                        headers={"Cache-Control": "no-store"})


def _who(request: Request) -> tuple[Optional[str], Optional[JSONResponse]]:
    """(signed-in email, None) or (None, 401 "Please sign in with your email first.") (D-065).
    Every write that records a person takes it from here; client-sent person fields are ignored."""
    email = identity.current(request)
    if not email:
        return None, _error(401, identity.NOT_SIGNED_IN)
    return email, None


def _startup_check() -> None:
    """Public mode (D-064): refuse to start when the answer-key folder is in the deployed copy."""
    if public_mode.is_public():
        present = public_mode.forbidden_folders_present(public_mode.load_settings())
        if present:
            raise RuntimeError("Public mode refused to start: these folders must not be on the server: "
                               + ", ".join(present) + ". Deploy from a copy without them.")
        log.info("Public mode is ON (online demo).")


_startup_check()


@app.on_event("startup")
def _persist_start() -> None:
    """D-083: restore the stored files before serving, then keep syncing (only with DATABASE_URL)."""
    persist.startup()


@app.on_event("shutdown")
def _persist_stop() -> None:
    """D-083: final sync when the host stops or puts the app to sleep (SIGTERM)."""
    persist.shutdown()


def _public_refusal(request: Request) -> Optional[JSONResponse]:
    """Public mode rules for one request (D-064), or None to let it through."""
    s = public_mode.load_settings()
    if not public_mode.host_allowed(request.headers.get("host", ""), s):
        return _error(400, public_mode.BAD_HOST)
    if public_mode.forbidden_folders_present(s):
        return _error(503, "This server is not set up correctly; please contact the team.")
    method, path = request.method, request.url.path
    if public_mode.hidden_path(path, s):
        return _error(404, f"There is no API address {path}.")
    if public_mode.is_settings_change(method, path, s) and not s.get("settings_changes_enabled_online"):
        return _error(403, public_mode.SETTINGS_OFF)
    mo_off = model_service.public_refusal(path)  # D-074: model service off online (any method)
    if mo_off:
        return _error(403, mo_off)
    # V2 (D-076): the team-passcode editing lock is replaced by accounts and roles (_guard below).
    return None


@app.middleware("http")
async def _guard(request: Request, call_next):
    """Local-only host check (NFR-07, D-037): a request addressed to another host name gets 400 in
    JSON (defect D-07). In public mode (D-064) the allowed hosts, the editing lock and the security
    headers come from config/deploy_settings_v1.1.yaml. Any unexpected error -> 500 with a plain
    message; the traceback is logged, never returned."""
    public = public_mode.is_public()
    if public:
        if request.url.path.startswith("/api/"):
            # defect D-20: no byte ranges in public mode, so every answer is the full, masked body
            request.scope["headers"] = [(k, v) for k, v in request.scope["headers"]
                                        if k.lower() not in (b"range", b"if-range")]
        try:
            refusal = _public_refusal(request)
        except Exception:  # noqa: BLE001 - settings missing: refuse rather than open
            log.exception("Public mode settings could not be applied")
            return _error(503, "This server is not set up correctly; please contact the team.")
        if refusal is not None:
            return _with_security_headers(refusal)
    else:
        host = request.headers.get("host", "").split(":")[0].strip().lower()
        if host not in ALLOWED_HOSTS:
            return _error(400, "This application only answers on this computer: open it at "
                               "http://localhost:8501.")
    if request.url.path.startswith("/api/"):
        # V2 (D-076): sign-in and the role permission of this address (config/roles_v1.0.yaml)
        try:
            denied = accounts.authorize(request)
        except Exception:  # noqa: BLE001 - settings missing: refuse rather than open
            log.exception("Accounts settings could not be applied")
            denied = (503, accounts_api.SETTINGS_BROKEN)
        if denied is not None:
            return _with_security_headers(_error(*denied)) if public else _error(*denied)
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001 - last line of defence
        log.exception("Unexpected error on %s %s", request.method, request.url.path)
        response = _error(500, GENERIC_ERROR)
    if request.url.path.startswith("/api/"):
        accounts.renew_session(request, response)  # D-078: sliding 30-day session
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and response.status_code < 400:
            persist.flush()  # D-083: send the written files to the storage database now (no-op when off)
        response.headers.setdefault("Cache-Control", "no-store")
        if public:
            response = await _masked(request, response)
            if "accept-ranges" in response.headers:
                del response.headers["accept-ranges"]
    return _with_security_headers(response) if public else response


async def _masked(request: Request, response):
    """Public mode (D-065): other people's email addresses are masked in every API answer and
    download (JSON, text, CSV, HTML, Markdown, ZIP members); the signed-in person's own address
    stays in full. Local use: never called."""
    try:
        s = identity.load_settings()
    except Exception:  # noqa: BLE001 - no settings: mask nothing rather than fail every answer
        log.exception("Identity settings could not be read")
        return response
    if request.url.path.rstrip("/") in ("/api/identity", "/api/identity/sign-out") or \
            request.url.path.startswith(("/api/auth/", "/api/admin/")):
        return response  # own address only, or the people list for administrators (D-076)
    if not identity.should_mask(response.headers.get("content-type", ""), s):
        return response
    body = b""
    async for chunk in response.body_iterator:
        body += chunk if isinstance(chunk, bytes) else chunk.encode("utf-8")
    masked = identity.mask_bytes(body, response.headers.get("content-type", ""), s, identity.current(request))
    headers = {k: v for k, v in response.headers.items() if k.lower() != "content-length"}
    return Response(content=masked, status_code=response.status_code, headers=headers)


def _with_security_headers(response):
    try:
        for k, v in (public_mode.load_settings().get("security_headers") or {}).items():
            response.headers[str(k)] = str(v)
    except Exception:  # noqa: BLE001
        pass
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
def get_runs(dataset: Optional[str] = None, status: Optional[str] = None, q: Optional[str] = None,
             replay_of: Optional[str] = None, replays: Optional[str] = None,
             date_from: Optional[str] = None, date_to: Optional[str] = None,
             evidence_status: Optional[str] = None, min_completion: Optional[str] = None,
             evidence: Optional[str] = None):
    """All saved checks, newest first (aegis.pipeline.runs.list_runs; FR-UI-05). Optional filters
    (B6): dataset, status (comma lists), q (free text), replay_of, replays=exclude|only,
    date_from/date_to (YYYY-MM-DD, on started_at); (D-13, classic Runs page parity)
    evidence_status=COMPLETE|INCOMPLETE (comma list; ``evidence`` = same) and min_completion=0..100."""
    from aegis.pipeline.runs import list_runs

    fields = []
    ev_raw = evidence_status if evidence_status is not None else evidence
    ev_set = {x.strip().upper() for x in (ev_raw or "").split(",") if x.strip()}
    if ev_set - more_view.EVIDENCE_STATUSES:
        fields.append({"field": "evidence_status", "message": "Use COMPLETE or INCOMPLETE."})
    min_pct = None
    if min_completion is not None and min_completion.strip() != "":
        try:
            min_pct = float(min_completion)
        except ValueError:
            min_pct = None
        if min_pct is None or min_pct != min_pct or not 0 <= min_pct <= 100:
            fields.append({"field": "min_completion", "message": "Please give a number from 0 to 100."})
    for name, v in (("date_from", date_from), ("date_to", date_to)):
        if v and not _is_day(v):
            fields.append({"field": name, "message": "Please give a date like 2026-12-14."})
    if replays and replays not in ("exclude", "only"):
        fields.append({"field": "replays", "message": "Use exclude or only."})
    if fields:
        return _error(422, "Some values are missing or not valid.", fields=fields)
    imp = _import_settings_or_none()
    rows = [views.run_list_row(r, imp['dataset_key'] if imp else None) for r in list_runs()]
    return more_view.filter_runs(rows, dataset=dataset, status=status, q=q, replay_of=replay_of,
                                 replays=replays, date_from=date_from, date_to=date_to,
                                 evidence_status=ev_set or None, min_completion=min_pct)


def _is_day(v: str) -> bool:
    from datetime import date

    try:
        date.fromisoformat(v)
        return len(v) == 10
    except ValueError:
        return False


@app.get("/api/runs/{run_id}", tags=["runs"])
def get_run(run_id: str) -> dict:
    """Summary of one check: identity, status, 6 steps, counts, evidence, frozen/evaluated, replays
    (aegis.pipeline.runs.load_run + run_summary; FR-UI-01, FR-UI-06)."""
    imp = _import_settings_or_none()
    return views.run_detail(_run_dir(run_id), imp["dataset_key"] if imp else None)


# --------------------------------------------------------------------------- B2 endpoints
class StartRunBody(BaseModel):
    """Body of POST /api/runs. Defaults let the API answer with its own plain field messages."""

    dataset: str = ""
    run_by: Optional[str] = None  # ignored (D-065): the signed-in email is used
    profile_version: Optional[str] = None
    import_id: Optional[str] = None  # dataset "imported" (D-060): which saved import to check


def _settings_error(exc: Exception) -> HTTPException:
    log.error("Settings problem: %s", exc)
    return HTTPException(500, f"The AEGIS settings could not be read: {exc}")


@app.post("/api/runs", status_code=202, tags=["runs"])
def start_run(body: StartRunBody, request: Request) -> JSONResponse:
    """Start a check (FR-UI-01): aegis.pipeline.runner.run(RunRequest(dataset, run_by, profile_path))
    in the background; answers at once with a job id to poll (GET /api/jobs/{job_id})."""
    from aegis.config import ConfigError, load_app_settings, load_profile
    from aegis.context import default_profile_path
    from aegis.models import RunRequest

    run_by, refused = _who(request)  # D-065: the signed-in email; body.run_by is ignored
    if refused:
        return refused
    try:
        app_settings = load_app_settings()
    except ConfigError as exc:
        raise _settings_error(exc) from None
    dataset = (body.dataset or "").strip()
    fields: list[dict] = []
    imp_settings = _import_settings_or_none()
    imp_key = imp_settings["dataset_key"] if imp_settings else None
    input_path = meta_path = None
    if imp_key and dataset == imp_key:
        found = imports_view.find_import((body.import_id or "").strip(), imp_settings)
        if not (body.import_id or "").strip():
            fields.append({"field": "import_id", "message": "Please choose or import the file to check."})
        elif found is None:
            fields.append({"field": "import_id", "message": f"No imported file with the ID {body.import_id}."})
        else:
            input_path, meta_path = str(found[0]), str(found[1])
    elif dataset not in app_settings.datasets:
        fields.append({"field": "dataset", "message": "Please choose the data to check: "
                       + " or ".join(list(app_settings.datasets) + ([imp_key] if imp_key else [])) + "."})
    elif not app_settings.dataset_file(dataset).is_file():
        fields.append({"field": "dataset", "message": "The data file for this choice was not found: "
                       + app_settings.datasets[dataset].file})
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
    request = RunRequest(dataset=dataset, run_by=run_by, profile_path=profile_path,
                         input_path=input_path, meta_path=meta_path)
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
    the execution log as it grows (FR-EVD-12), and the RunResult when finished. Poll-safe.
    D-084: also a language model question (job_id LLM-...): the view of GET /api/model-opinion/llm/jobs/{job_id}."""
    job = jobs.registry.get(job_id)
    if job is None:
        llm_job = llm_opinion.get_job(job_id)
        if llm_job is not None:
            return views.json_safe(llm_job.view())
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
    out = [views.dataset_info(key, app_settings, prof) for key in app_settings.datasets]
    imp = _import_settings_or_none()
    for item in out:  # D-060: example file to download (public data only, from the import settings)
        ok = imp is not None and imports_view.downloadable_file(item["key"], imp, app_settings) is not None
        item["download_path"] = f"/api/datasets/{item['key']}/file.csv" if ok else None
    if imp is not None:
        try:
            items = imports_view.list_imports(imp)
        except ConfigError as exc:
            raise _settings_error(exc) from None
        out.append(views.json_safe({
            "key": imp["dataset_key"], "kind": "import", "file_name": None, "file_found": bool(items),
            "version": None, "rows": None, "countries": list(prof.countries),
            "country_names": dict(prof.countries),
            "series": [{"key": k, "unit": v.unit, "label": v.label} for k, v in prof.series.items()],
            "first_period": prof.periods.first, "last_period": prof.periods.last,
            "download_date": None, "sha256": None, "derived_from_reference": False, "sources": [],
            "download_path": None, "imports_count": len(items), "latest_import": items[0] if items else None,
            "required_columns": imp["required_columns"], "allowed_extensions": imp["allowed_extensions"],
            "max_bytes": imp["max_bytes"],
            # BIS portal files (import settings v1.1 'bis' section): limits shown on the import screen
            "bis_limits": ({k: imp["bis"].get(k) for k in ("max_files", "max_zip_bytes", "max_csv_bytes")}
                           if isinstance(imp.get("bis"), dict) else None),
            "description": "Your own file: the AEGIS template, or the WS_TC / WS_CREDIT_GAP files downloaded "
                           "from the BIS data portal (.zip or .csv, several at once)."}))
    return out


def _import_settings_or_none() -> Optional[dict]:
    """Import settings (D-060), or None when the file is missing (then no import option)."""
    from aegis.config import ConfigError

    try:
        return imports_view.load_import_settings()
    except ConfigError as exc:
        log.warning("Import settings not available: %s", exc)
        return None


def _gov_settings() -> Optional[dict]:
    """Governance settings named in the app settings (governance_settings), read by aegis'
    load_settings; None -> aegis default file (same file in a normal install)."""
    from aegis.config import load_app_settings
    from aegis.governance.change import load_settings

    path = getattr(load_app_settings(), "governance_settings", None)
    return load_settings(path) if path else None


def _gov_settings_path() -> Optional[str]:
    from aegis.config import load_app_settings

    return getattr(load_app_settings(), "governance_settings", None)


@app.get("/api/profiles", tags=["settings"])
def get_profiles() -> dict:
    """Active settings version and all versions in config/ (aegis.governance.change.active_profile,
    profile_versions; FR-GOV-03)."""
    from aegis.governance.change import active_profile, profile_versions

    try:
        gs = _gov_settings()
        active = active_profile(gs)
        versions = profile_versions(gs)
    except Exception as exc:  # noqa: BLE001
        raise _settings_error(exc) from None
    return views.json_safe({"active": active, "versions": versions})


# --------------------------------------------------------------------------- B3 endpoints
@app.get("/api/runs/{run_id}/alerts", tags=["alerts"])
def get_alerts(run_id: str, country: Optional[str] = None, period_from: Optional[str] = None,
               period_to: Optional[str] = None, severity: Optional[str] = None,
               method: Optional[str] = None, status: Optional[str] = None, reason: Optional[str] = None,
               series: Optional[str] = None, q: Optional[str] = None, sort: Optional[str] = None):
    """Things to check (FR-UI-02, FR-UI-12): the run's alerts as stored, in the run's ranking order;
    filters only filter (comma-separated lists allowed). Counts and facets are over the whole run."""
    run_dir = _run_dir(run_id)
    try:
        return alerts_view.alerts_payload(run_dir, dict(
            country=country, period_from=period_from, period_to=period_to, severity=severity,
            method=method, status=status, reason=reason, series=series, q=q, sort=sort))
    except alerts_view.BadFilter as exc:
        return _error(422, "Some values are missing or not valid.",
                      fields=[{"field": exc.field, "message": exc.message}])


@app.get("/api/runs/{run_id}/alerts.csv", tags=["alerts"])
def get_alerts_csv(run_id: str, country: Optional[str] = None, period_from: Optional[str] = None,
                   period_to: Optional[str] = None, severity: Optional[str] = None,
                   method: Optional[str] = None, status: Optional[str] = None, reason: Optional[str] = None,
                   series: Optional[str] = None, q: Optional[str] = None):
    """Download of the run's alerts file as written by the run (stage4_alerts.csv, else the latest
    evidence alerts_dataset.csv) plus a last column current_decision (decision D-046). With the same
    filters as GET .../alerts, only the matching rows (classic "Download the filtered alerts")."""
    run_dir = _run_dir(run_id)
    params = dict(country=country, period_from=period_from, period_to=period_to, severity=severity,
                  method=method, status=status, reason=reason, series=series, q=q)
    only = None
    if any(v for v in params.values()):
        try:
            shown = alerts_view.alerts_payload(run_dir, params)["alerts"]
        except alerts_view.BadFilter as exc:
            return _error(422, "Some values are missing or not valid.",
                          fields=[{"field": exc.field, "message": exc.message}])
        only = {a["alert_id"] for a in shown}
    text = alerts_view.alerts_csv_with_decisions(run_dir, only)
    if text is None:
        raise HTTPException(404, "This check has no list of alerts to download.")
    name = f"{run_id}_alerts{'_filtered' if only is not None else ''}.csv"
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="{name}"'})


# --------------------------------------------------------------------------- B4 endpoints
class DecisionBody(BaseModel):
    """Body of POST /api/runs/{run_id}/reviews. Field names = reviews.jsonl names (ReviewDecision);
    ``target_date`` is accepted as another name for ``target_review_date``. Any other field is passed
    to aegis, which refuses it with a plain message."""

    model_config = {"extra": "allow"}
    alert_id: Optional[str] = None
    status: Optional[str] = None
    reviewer_id: Optional[str] = None  # ignored (D-065): the signed-in email is used
    reason: Optional[str] = None
    proposed_action: Optional[str] = None
    why_valid: Optional[str] = None
    feedback_label: Optional[str] = None
    information_needed: Optional[str] = None
    follow_up_owner: Optional[str] = None
    target_review_date: Optional[str] = None
    role: Optional[str] = None


class LlmAskBody(BaseModel):
    lang: Optional[str] = None  # D-087: answer language fr / en (the screen's language); missing = default


class CloseBody(BaseModel):
    closed_by: Optional[str] = None  # ignored (D-065)
    role: Optional[str] = None


@app.get("/api/review-rules", tags=["review"])
def get_review_rules(run_id: Optional[str] = None) -> dict:
    """RV-01 rules as stored (FR-REV-01/02): statuses, required fields per status, feedback labels.
    With ?run_id= the profile saved with that run (the one its decisions are checked against);
    otherwise the active profile."""
    from aegis.config import ConfigError, load_app_settings, load_catalogue, load_profile
    from aegis.context import default_profile_path

    try:
        if run_id:
            from aegis.pipeline.review import run_catalogue, run_profile

            d = _run_dir(run_id)
            profile, catalogue = run_profile(d), run_catalogue(d)
        else:
            app_settings = load_app_settings()
            profile = load_profile(default_profile_path(app_settings))
            catalogue = load_catalogue(app_settings.catalogue_path)
    except (ConfigError, FileNotFoundError) as exc:
        raise _settings_error(exc) from None
    return review_view.review_rules(profile, catalogue)


@app.get("/api/runs/{run_id}/reviews", tags=["review"])
def get_reviews(run_id: str) -> dict:
    """Every decision version (append-only reviews.jsonl), latest per alert, current status,
    counts and overdue Deferred reminders (RV-02)."""
    return review_view.reviews_payload(_run_dir(run_id))


@app.post("/api/runs/{run_id}/reviews", status_code=201, tags=["review"])
def post_review(run_id: str, body: DecisionBody, request: Request):
    """Save a decision (FR-REV-02/03): role check (FR-UI-11), then aegis record_decision
    (validate_decision + append version n+1). 422 lists every aegis message, mapped to its field."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    data = body.model_dump()
    data.update(body.model_extra or {})
    data["reviewer_id"] = who  # D-065: the client's reviewer_id is ignored
    # V2 (D-076): the client's "role" is ignored; permission reviews.decide was checked by _guard
    saved, errors = review_view.record(run_dir, data)
    if errors is not None:
        return JSONResponse(status_code=422, content=review_view.errors_payload(errors),
                            headers={"Cache-Control": "no-store"})
    return JSONResponse(status_code=201, headers={"Cache-Control": "no-store"},
                        content=views.json_safe({"decision": saved, "progress": review_view.progress(run_dir)}))


@app.post("/api/runs/{run_id}/close-review", tags=["review"])
def post_close_review(run_id: str, body: CloseBody, request: Request):
    """Close the review (FR-REV-04): aegis close_review builds a NEW evidence version including the
    decisions (trigger "review"); earlier versions are kept unchanged."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)  # V2 (D-076): permission reviews.close checked by _guard
    log.info("Review of %s closed by %s", run_id, who)
    try:
        out = review_view.close(run_dir)
    except Exception as exc:  # noqa: BLE001 - aegis refusal: its own plain message
        log.exception("close_review refused for %s", run_id)
        return _error(409, f"The proof folder could not be updated: {exc}")
    out["closed_by"] = who
    out["progress"] = review_view.progress(run_dir)
    return out


@app.get("/api/runs/{run_id}/feedback.csv", tags=["review"])
def get_feedback_csv(run_id: str):
    """FR-REV-06 feedback export (alert_id, method, status, feedback_label of the latest decisions),
    from aegis.pipeline.review.feedback_csv_text. Nothing is written."""
    from aegis.pipeline.review import feedback_csv_text

    text = feedback_csv_text(_run_dir(run_id))
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="{run_id}_feedback.csv"'})


# --------------------------------------------------------------------------- B5 endpoints
class VerifyBody(BaseModel):
    version: Optional[int] = None


class ReplayBody(BaseModel):
    run_by: Optional[str] = None  # ignored (D-065)


@app.get("/api/runs/{run_id}/evidence", tags=["evidence"])
def get_evidence(run_id: str, version: Optional[int] = None) -> dict:
    """Proof folder (FR-UI-06): latest or given evidence version as stored (completeness,
    10 components, missing items, blockers, EV-01..04, manifest files)."""
    run_dir = _run_dir(run_id)
    out = evidence_view.evidence_payload(run_dir, version)
    if out is None:
        if not evidence_view.versions_of(run_dir):
            raise HTTPException(404, "This check has no proof folder yet.")
        raise HTTPException(404, f"There is no proof folder version {version} for this check.")
    return out


@app.post("/api/runs/{run_id}/verify", tags=["evidence"])
def post_verify(run_id: str, body: Optional[VerifyBody] = None) -> dict:
    """Check nothing was changed (EV-03): aegis.evidence.verify.verify recomputes every SHA-256 of
    the manifest of the version (latest by default). Read-only: nothing is written."""
    run_dir = _run_dir(run_id)
    version = body.version if body else None
    versions = evidence_view.versions_of(run_dir)
    if not versions:
        raise HTTPException(404, "This check has no proof folder yet.")
    if version is not None and version not in versions:
        raise HTTPException(404, f"There is no proof folder version {version} for this check.")
    return evidence_view.verify_payload(run_dir, version)


@app.post("/api/runs/{run_id}/replay", status_code=202, tags=["evidence"])
def post_replay(run_id: str, request: Request, body: Optional[ReplayBody] = None):
    """Run it again and compare (EV-04): aegis.evidence.replay.replay in a background job (kind
    "replay"); poll GET /api/jobs/{job_id}. The replay creates a new run and writes the comparison
    file replay_<new run>.json in both run folders (aegis behaviour)."""
    run_by, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    ident = views.read_json(run_dir / "run.json")
    ident = ident if isinstance(ident, dict) else {}
    if ident.get("status") == "RUNNING":
        return _error(409, "This check is still running. Please wait until it has finished.")
    try:
        from aegis.pipeline.review import run_profile

        tz = run_profile(run_dir).review.timezone
    except Exception:  # noqa: BLE001 - aegis replay gives the plain refusal itself
        tz = "UTC"
    if jobs.registry.running() is not None:
        return _error(409, "A check is already running. Please wait until it has finished.")
    try:
        job = jobs.registry.start_replay(run_dir, run_by, ident.get("dataset") or "replay", tz)
    except jobs.JobBusy:
        return _error(409, "A check is already running. Please wait until it has finished.")
    return JSONResponse(status_code=202, headers={"Cache-Control": "no-store"},
                        content={"job_id": job.job_id, "kind": "replay", "replay_of": job.replay_of,
                                 "run_id": job.find_run_id(), "status": job.status})


@app.get("/api/runs/{run_id}/files/{path:path}", tags=["evidence"])
def get_run_file(run_id: str, path: str):
    """A file of the run folder (report.html shown in the browser, other files downloaded).
    Anything outside the run folder is refused (404)."""
    run_dir = _run_dir(run_id)
    p = evidence_view.safe_file(run_dir, path)
    if p is None:
        raise HTTPException(404, "File not found in this check.")
    if p.suffix.lower() in (".html", ".htm"):
        return FileResponse(p, media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-store", "Content-Disposition": "inline"})
    return FileResponse(p, filename=p.name, headers={"Cache-Control": "no-store"})


@app.get("/api/runs/{run_id}/evidence/{version}/download", tags=["evidence"])
def get_evidence_zip(run_id: str, version: int, include: Optional[str] = None):
    """Zip of the folder evidence_v<version>, built in memory (nothing written). With
    ?include=manifest also every run file listed in its manifest (the complete pack)."""
    run_dir = _run_dir(run_id)
    data = evidence_view.evidence_zip(run_dir, version, include_manifest_files=(include == "manifest"))
    if data is None:
        raise HTTPException(404, f"There is no proof folder version {version} for this check.")
    name = f"{run_id}_evidence_v{version}{'_full' if include == 'manifest' else ''}.zip"
    return Response(content=data, media_type="application/zip",
                    headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{name}"'})


# --------------------------------------------------------------------------- D-074 model service
def _model_error(exc: "model_service.ModelServiceError") -> JSONResponse:
    return _error(exc.status, exc.message)


@app.get("/api/model-service/status", tags=["model-service"])
def get_model_service_status(request: Request, check: bool = False):
    """D-074: {available, reason_if_not, label, note, engine, top_k, service_host, settings_version}.
    No network call unless ``check=true`` (sign-in needed): then GET /health and /models of the service
    are called now and ``check`` = {reachable, health, model_versions, latency_ms, error}. Never the key."""
    public = public_mode.is_public()
    if not check:
        return model_service.status(public)
    _who_email, refused = _who(request)
    if refused:
        return refused
    return model_service.check(public)


@app.get("/api/runs/{run_id}/quality/model-opinion", tags=["model-service"])
def get_quality_model_opinion(run_id: str, request: Request):
    """D-074: experimental volume-stability opinion (Stable / Drifting / Broken) from the run's stage 1/2
    quality numbers. Information only: changes nothing. Logged in runs/<id>/model_opinions.jsonl."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    try:
        return views.json_safe(model_service.quality_opinion(run_dir, who, public_mode.is_public()))
    except model_service.ModelServiceError as exc:
        return _model_error(exc)


# ---- D-084 language model opinion (background job, on click only)
@app.post("/api/runs/{run_id}/alerts/{alert_id:path}/model-opinion/llm", status_code=202, tags=["model-service"])
def post_alert_llm_opinion(run_id: str, alert_id: str, request: Request, body: Optional[LlmAskBody] = None,
                           lang: Optional[str] = None):
    """D-084: ask the team's fine-tuned language model which control applies to this alert. D-087: optional
    body {"lang": "en" | "fr"} (or ?lang=; the body wins), missing = the settings default, another value =
    422 with a plain message; the answer is asked in that language. Answers at once
    with {job_id}; poll GET /api/jobs/{job_id} (or /api/model-opinion/llm/jobs/{job_id}) (one answer takes 34-49 s). 409 when the
    model is already answering; 403 on practice-data (test) runs. Information only; logged in
    runs/<id>/model_opinions.jsonl (kind "llm")."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    try:
        job = llm_opinion.start(run_dir, alert_id, who, public_mode.is_public(),
                                lang=(body.lang if body is not None and body.lang is not None else lang))
    except model_service.ModelServiceError as exc:
        return _model_error(exc)
    return JSONResponse(status_code=202, headers={"Cache-Control": "no-store"}, content={"job_id": job.job_id})


@app.get("/api/model-opinion/llm/jobs/{job_id}", tags=["model-service"])
def get_llm_job(job_id: str):
    """D-084: {job_id, kind "llm", status RUNNING | DONE | FAILED, run_id, alert_id, asked_by, created_at,
    ended_at} + "llm" and "result": {"llm"} (DONE) or "detail" (FAILED, plain message). Jobs live in memory.
    Same view as GET /api/jobs/{job_id}."""
    job = llm_opinion.get_job(job_id)
    if job is None:
        raise HTTPException(404, f"No language model question with the ID {job_id} (the server may have restarted).")
    return views.json_safe(job.view())


@app.get("/api/runs/{run_id}/alerts/{alert_id:path}/model-opinion/llm", tags=["model-service"])
def get_alert_llm_latest(run_id: str, alert_id: str):
    """D-084: no model call. {llm_latest (latest answer on this alert or null), llm_available,
    llm_unavailable_reason, llm_running_job_id}."""
    run_dir = _run_dir(run_id)
    return views.json_safe(llm_opinion.latest_block(run_dir, alert_id, public_mode.is_public()))


@app.get("/api/runs/{run_id}/alerts/{alert_id:path}/model-opinion", tags=["model-service"])
def get_alert_model_opinion(run_id: str, alert_id: str, request: Request):
    """D-074: experimental model opinion on one alert: plausibility of its quarter (Plausible / Doubtful /
    Implausible) and the controls that best match its summary. Information only: never changes the alert,
    its score or severity. Each call is logged in runs/<id>/model_opinions.jsonl. D-084: also
    llm_latest / llm_available / llm_unavailable_reason / llm_running_job_id (no language model call)."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    try:
        out = model_service.alert_opinion(run_dir, alert_id, who, public_mode.is_public())
    except model_service.ModelServiceError as exc:
        return _model_error(exc)
    out.update(llm_opinion.latest_block(run_dir, alert_id, public_mode.is_public()))
    return views.json_safe(out)


@app.get("/api/runs/{run_id}/alerts/{alert_id:path}/reviews", tags=["review"])
def get_alert_reviews(run_id: str, alert_id: str) -> dict:
    """Every decision version on one alert, oldest first (decision_history)."""
    out = review_view.alert_reviews_payload(_run_dir(run_id), alert_id)
    if out is None:
        raise HTTPException(404, f"No alert with the ID {alert_id} in this check.")
    return out


@app.get("/api/runs/{run_id}/alerts/{alert_id:path}", tags=["alerts"])
def get_alert(run_id: str, alert_id: str) -> dict:
    """One alert (FR-UI-03): all stored fields, its group, decision history and the chart data.
    Alert IDs may contain '/' (run-level AN08, period N/A): send them URL-encoded."""
    run_dir = _run_dir(run_id)
    out = alerts_view.alert_detail(run_dir, alert_id)
    if out is None:
        raise HTTPException(404, f"No alert with the ID {alert_id} in this check.")
    return out


# --------------------------------------------------------------------------- B6 endpoints
class ByBody(BaseModel):
    by: Optional[str] = None  # ignored (D-065)
    role: Optional[str] = None


# ---- Practice results (FR-UI-07, FR-EVAL-01..03). The API never opens data/sealed (CLAUDE.md §5.3).
@app.get("/api/runs/{run_id}/evaluation", tags=["practice"])
def get_evaluation(run_id: str) -> dict:
    """Stored frozen.json / evaluation.json as they are, plus state flags (can_freeze, ...)."""
    return practice_view.evaluation_payload(_run_dir(run_id))


@app.post("/api/runs/{run_id}/freeze", tags=["practice"])
def post_freeze(run_id: str, request: Request, body: Optional[ByBody] = None):
    """Lock the answers (FR-EVAL-01): aegis.evaluation.freeze.freeze. Refusal -> 409, verbatim.
    Already frozen -> 200 with already_frozen true (nothing written)."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    from aegis.evaluation.freeze import FreezeRefused

    refusal = practice_view.imported_refusal(run_dir)
    if refusal:
        return _error(409, refusal)
    try:
        out = practice_view.do_freeze(run_dir, who)
    except FreezeRefused as exc:
        return _error(409, str(exc))
    return out


@app.post("/api/runs/{run_id}/evaluate", tags=["practice"])
def post_evaluate(run_id: str, request: Request, body: Optional[ByBody] = None):
    """Open the answer card and compare (FR-EVAL-03): aegis.evaluation.evaluate.evaluate, which
    refuses unfrozen runs before reading the register. Refusals -> 409 with aegis' message.
    ``by`` goes to the server log (evaluate has no parameter for it)."""
    who, refused = _who(request)
    if refused:
        return refused
    run_dir = _run_dir(run_id)
    from aegis.config import ConfigError
    from aegis.evaluation.evaluate import EvaluationRefused

    log.info("Evaluation of %s requested by %s", run_id, who)
    refusal = practice_view.imported_refusal(run_dir)
    if refusal:
        return _error(409, refusal)
    if public_mode.is_public() and not public_mode.answer_card_present():
        return _error(409, public_mode.NO_ANSWER_CARD)  # D-064: answer key stays on the team PC
    try:
        return practice_view.do_evaluate(run_dir)
    except (EvaluationRefused, ConfigError, FileNotFoundError) as exc:
        return _error(409, str(exc))


# ---- Reviewer timing test (FR-UI-08) over aegis.evaluation.reviewer_time (its storage and checks)
RT_NOT_YOURS = "This timing session belongs to another person: only they can record its decisions."
class RtSessionBody(BaseModel):
    run_id: str = ""
    reviewer_id: Optional[str] = None  # ignored (D-065): the participant is the signed-in email
    format_order: str = "AB"
    n_alerts: Optional[int] = None
    alert_ids: Optional[list[str]] = None
    label: str = "rehearsal"


class RtDecisionBody(BaseModel):
    format: str = ""
    alert_id: str = ""
    status: str = ""
    seconds: Optional[float] = None
    started_at: Optional[str] = None
    ended_at: Optional[str] = None


def _rt_error(exc: Exception) -> JSONResponse:
    msg = str(exc)
    return _error(422, msg, fields=[{"field": more_view.field_for(msg, more_view.RT_FIELD_HINTS),
                                     "message": msg}])


def _rt():
    import importlib

    return importlib.import_module("aegis.evaluation.reviewer_time")


@app.get("/api/reviewer-time/settings", tags=["reviewer-time"])
def get_rt_settings() -> dict:
    """Limits and labels of the timing test (config/reviewer_time_test_v1.0.yaml)."""
    s = dict(_rt().load_settings())
    s.pop("_source", None)
    s.pop("storage_dir", None)
    return views.json_safe(s)


@app.get("/api/reviewer-time/sessions", tags=["reviewer-time"])
def get_rt_sessions(run_id: Optional[str] = None) -> list[dict]:
    """All sessions (oldest first) with progress (reviewer_time.list_sessions)."""
    return views.json_safe(_rt().list_sessions(run_id))


@app.post("/api/reviewer-time/sessions", status_code=201, tags=["reviewer-time"])
def post_rt_session(body: RtSessionBody, request: Request):
    """Set up a session (reviewer_time.create_session): 10-20 alerts picked by the existing seeded
    selection (or given), reviewer, order AB/BA, label real/rehearsal. Refusal -> 422 verbatim."""
    who, refused = _who(request)
    if refused:
        return refused
    rt = _rt()
    if not (body.run_id or "").strip():
        return _error(422, "Some values are missing or not valid.",
                      fields=[{"field": "run_id", "message": "Please choose the check to use."}])
    _run_dir(body.run_id)  # 404 for an unknown check
    try:
        sess = rt.create_session(body.run_id, who, body.format_order, alert_ids=body.alert_ids,
                                 n_alerts=body.n_alerts, label=body.label)
    except (rt.ReviewerTimeError, FileNotFoundError) as exc:
        return _rt_error(exc)
    return JSONResponse(status_code=201, content=views.json_safe(sess), headers={"Cache-Control": "no-store"})


@app.get("/api/reviewer-time/sessions/{session_id}", tags=["reviewer-time"])
def get_rt_session(session_id: str):
    """One session: its definition, every timed decision (all versions), latest per format+alert."""
    rt = _rt()
    try:
        sess = rt.load_session(session_id)
    except rt.ReviewerTimeError as exc:
        raise HTTPException(404, str(exc)) from None
    latest = rt.latest_decisions(session_id)
    return views.json_safe({"session": sess, "decisions": rt.decisions(session_id),
                            "latest": [d for _k, d in sorted(latest.items())],
                            "progress": {f: sum(1 for (fmt, _a) in latest if fmt == f) for f in rt.FORMATS},
                            "n_alerts": sess.get("n_alerts")})


@app.get("/api/reviewer-time/sessions/{session_id}/alerts", tags=["reviewer-time"])
def get_rt_alerts(session_id: str, format: str = "A"):  # noqa: A002 - query name of the API
    """Alerts of the session in format A (series, period, score) or B (explained, ranked)."""
    rt = _rt()
    try:
        sess = rt.load_session(session_id)
    except rt.ReviewerTimeError as exc:
        raise HTTPException(404, str(exc)) from None
    try:
        rows = rt.session_alerts(session_id, format)
    except rt.ReviewerTimeError as exc:
        return _rt_error(exc)
    if (format or "").upper() == "B":  # explained alerts: + French display text (D-086), nothing written
        try:
            run_dir = _run_dir(str(sess.get("run_id") or ""))
            rows = alerts_view.add_summary_fr(rows, alerts_view._run_profile(run_dir))
        except Exception:  # noqa: BLE001 - display only: the English text is still there
            rows = [dict(r, summary_fr=None) for r in rows]
    return views.json_safe(rows)


@app.post("/api/reviewer-time/sessions/{session_id}/decisions", status_code=201, tags=["reviewer-time"])
def post_rt_decision(session_id: str, body: RtDecisionBody, request: Request):
    """Record one timed decision (reviewer_time.record_decision, append-only, version n+1). Only
    the session's participant (the signed-in email that set it up) can record (D-065)."""
    who, refused = _who(request)
    if refused:
        return refused
    rt = _rt()
    try:
        sess = rt.load_session(session_id)
    except rt.ReviewerTimeError as exc:
        raise HTTPException(404, str(exc)) from None
    if str(sess.get("reviewer_id") or "").lower() != who:
        return _error(403, RT_NOT_YOURS)
    try:
        rec = rt.record_decision(session_id, body.format, body.alert_id, body.status, body.seconds,
                                 started_at=body.started_at, ended_at=body.ended_at)
    except rt.ReviewerTimeError as exc:
        return _rt_error(exc)
    return JSONResponse(status_code=201, content=views.json_safe(rec), headers={"Cache-Control": "no-store"})


@app.get("/api/reviewer-time/sessions/{session_id}/results", tags=["reviewer-time"])
def get_rt_results(session_id: str):
    """Results of one session (reviewer_time.summarize): median per format, agreement %, unresolved."""
    rt = _rt()
    try:
        rt.load_session(session_id)
    except rt.ReviewerTimeError as exc:
        raise HTTPException(404, str(exc)) from None
    return views.json_safe(rt.summarize(session_id))


@app.get("/api/reviewer-time/summary", tags=["reviewer-time"])
def get_rt_summary(label: Optional[str] = None):
    """Results over all sessions (optionally only label=real or label=rehearsal)."""
    rt = _rt()
    if label and label not in rt.load_settings()["labels"]:
        return _error(422, "Some values are missing or not valid.",
                      fields=[{"field": "label", "message": "Use real or rehearsal."}])
    return views.json_safe(rt.summarize(None, label=label))


# ---- Trends over time (FR-UI-09)
@app.get("/api/monitoring", tags=["trends"])
def get_monitoring(dataset: Optional[str] = None, replays: Optional[str] = "exclude") -> dict:
    """Per run (oldest first) counts as stored + evaluated runs + thresholds in use. aegis has no
    monitoring function: assembled from the run summaries only (no new statistic)."""
    from aegis.config import ConfigError, load_app_settings, load_profile
    from aegis.context import default_profile_path
    from aegis.pipeline.runs import list_runs

    try:
        prof = load_profile(default_profile_path(load_app_settings()))
    except ConfigError:
        prof = None
    rows = more_view.filter_runs(list_runs(), dataset=dataset, replays=replays)
    return more_view.monitoring_payload(rows, prof)


# ---- Settings & changes (FR-UI-10, FR-GOV-03)
class ChangeBody(BaseModel):
    param: str = ""
    value: Any = None
    requested_by: Optional[str] = None  # ignored (D-065): the signed-in email
    reason: str = ""
    approved_by: Optional[str] = None   # ignored (D-065): the signed-in control owner approves
    activate: bool = True  # classic Governance page checkbox "make the new version active if ... passes"
    role: Optional[str] = None


class ActivateBody(BaseModel):
    version: Optional[str] = None
    path: Optional[str] = None
    by: Optional[str] = None  # ignored (D-065)
    reason: str = ""
    role: Optional[str] = None


# V2 (D-076): who may request, approve or roll back a settings change comes from the account roles
# (config/roles_v1.0.yaml: settings.request / settings.approve); the body "role" is ignored.


@app.get("/api/settings", tags=["settings"])
def get_settings() -> dict:
    """The active profile (read-only): version, full content, the thresholds in use."""
    from aegis.config import load_profile
    from aegis.governance.change import active_profile, active_profile_path

    try:
        gs = _gov_settings()  # same governance file as /api/profiles and /api/changes (D-11)
        active = active_profile(gs)
        prof = load_profile(active_profile_path(gs))
    except Exception as exc:  # noqa: BLE001
        raise _settings_error(exc) from None
    return more_view.settings_payload(active, prof)


@app.get("/api/catalogue", tags=["settings"])
def get_catalogue() -> dict:
    """The control catalogue in use (app settings catalogue), every control with all its fields."""
    from aegis.config import ConfigError, load_app_settings, load_catalogue

    try:
        app_settings = load_app_settings()
        cat = load_catalogue(app_settings.catalogue_path)
    except ConfigError as exc:
        raise _settings_error(exc) from None
    return more_view.catalogue_payload(cat, app_settings.catalogue_path)


@app.get("/api/changes", tags=["settings"])
def get_changes() -> list[dict]:
    """The change log, newest first (aegis.governance.change.read_change_log)."""
    from aegis.governance.change import read_change_log

    try:
        from aegis.governance.approval import with_approvals

        gs = _gov_settings()
        log_rows = with_approvals(read_change_log(gs), gs)  # D-076: + approval {status, by, at, reason}
    except Exception as exc:  # noqa: BLE001
        raise _settings_error(exc) from None
    return views.json_safe(list(reversed(log_rows)))


@app.post("/api/changes", status_code=202, tags=["settings"])
def post_change(body: ChangeBody, request: Request):
    """Request a settings change (FR-GOV-03): aegis.governance.change.request_change in a background
    job (kind "change"): new profile version, old one kept, non-regression (two runs), change log.
    Its refusals (ChangeRefused) end the job as REFUSED with the message verbatim."""
    from aegis.config import ConfigError, load_app_settings

    who, refused = _who(request)
    if refused:
        return refused
    fields = []  # V2 (D-076): permission settings.request checked by _guard; body.role ignored
    if not (body.param or "").strip():
        fields.append({"field": "param", "message": "Please choose the setting to change."})
    if body.value is None or (isinstance(body.value, str) and not body.value.strip()):
        fields.append({"field": "value", "message": "Please give the new value."})
    if fields:
        return _error(422, "Some values are missing or not valid.", fields=fields)
    try:
        runs_root = load_app_settings().runs_path
    except ConfigError as exc:
        raise _settings_error(exc) from None
    # V2 four-eyes (D-076): the request never activates; another approver decides
    # (POST /api/changes/{change_id}/approve | reject, api/approval_api.py). body.activate is ignored.
    kwargs = {"param": body.param.strip(), "value": body.value, "requested_by": who,
              "reason": body.reason, "approved_by": None,
              "activate": False, "settings_path": _gov_settings_path()}
    if jobs.registry.running() is not None:
        return _error(409, "A check is already running. Please wait until it has finished.")
    try:
        job = jobs.registry.start_change(kwargs, runs_root=runs_root)
    except jobs.JobBusy:
        return _error(409, "A check is already running. Please wait until it has finished.")
    return JSONResponse(status_code=202, headers={"Cache-Control": "no-store"},
                        content={"job_id": job.job_id, "kind": "change", "status": job.status})


@app.post("/api/profiles/activate", tags=["settings"])
def post_activate_profile(body: ActivateBody, request: Request):
    """Make another existing, valid profile version the active one, e.g. roll back (D-053):
    aegis.governance.change.activate_profile (appends governance/active_profile.jsonl, edits
    nothing). Only files listed by profile_versions() can be chosen."""
    from aegis.config import ConfigError
    from aegis.governance.change import activate_profile, profile_versions

    who, refused = _who(request)
    if refused:
        return refused
    fields = []  # V2 (D-076): permission settings.approve checked by _guard; body.role ignored
    if not (body.version or body.path):
        fields.append({"field": "version", "message": "Please choose the settings version to make active."})
    if not (body.reason or "").strip():
        fields.append({"field": "reason", "message": "A reason is required."})
    try:
        versions = [v for v in profile_versions(_gov_settings()) if v.get("valid")]
    except Exception as exc:  # noqa: BLE001
        raise _settings_error(exc) from None
    target = None
    if body.path:
        target = next((v for v in versions if v.get("path") == body.path or v.get("file") == body.path), None)
        if target is None:
            fields.append({"field": "path", "message": f"There is no valid settings file {body.path}."})
    elif body.version:
        hits = sorted((v for v in versions if str(v.get("version")) == str(body.version)),
                      key=lambda v: not v.get("active"))
        target = hits[0] if hits else None
        if target is None:
            fields.append({"field": "version", "message": f"There is no valid settings version {body.version}."})
    if fields:
        return _error(422, "Some values are missing or not valid.", fields=fields)
    try:
        rec = activate_profile(target["path"], who, body.reason.strip(),
                               settings_path=_gov_settings_path())
    except (ConfigError, ValueError, OSError) as exc:
        return _error(409, str(exc))
    return views.json_safe({**rec, "message": f"Version {rec.get('version')} is now active."})


@app.get("/api/reviewer-time/sessions/{session_id}/results.md", tags=["reviewer-time"])
def get_rt_results_md(session_id: str):
    """Results of one session as Markdown (reviewer_time.results_markdown), as the classic page."""
    rt = _rt()
    try:
        rt.load_session(session_id)
    except rt.ReviewerTimeError as exc:
        raise HTTPException(404, str(exc)) from None
    md = rt.results_markdown(rt.summarize(session_id))
    return Response(content=md.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="{session_id}_results.md"'})


@app.get("/api/reviewer-time/summary.md", tags=["reviewer-time"])
def get_rt_summary_md(label: Optional[str] = None):
    """Results over all sessions (optionally one label) as Markdown (results_markdown)."""
    rt = _rt()
    if label and label not in rt.load_settings()["labels"]:
        return _error(422, "Some values are missing or not valid.",
                      fields=[{"field": "label", "message": "Use real or rehearsal."}])
    md = rt.results_markdown(rt.summarize(None, label=label))
    name = f"reviewer_time_results{'_' + label if label else ''}.md"
    return Response(content=md.encode("utf-8"), media_type="text/markdown; charset=utf-8",
                    headers={"Cache-Control": "no-store", "Content-Disposition": f'attachment; filename="{name}"'})


# ---- Import new data (D-060): quick pre-checks + save; the run itself is the normal pipeline
def _imports_settings():
    s = _import_settings_or_none()
    if s is None:
        raise HTTPException(503, "Importing a file is not available: the import settings file is missing "
                                 "or not valid.")
    return s


@app.get("/api/datasets/{key}/file.csv", tags=["imports"])
def get_dataset_file(key: str):
    """The original data file as an example of the format (D-060). Only datasets listed in the import
    settings' downloadable_datasets (the public reference data); never the practice file."""
    from aegis.config import ConfigError, load_app_settings

    s = _imports_settings()
    try:
        path = imports_view.downloadable_file(key, s, load_app_settings())
    except ConfigError as exc:
        raise _settings_error(exc) from None
    if path is None:
        raise HTTPException(404, "This data file cannot be downloaded.")
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename=path.name,
                        headers={"Cache-Control": "no-store"})


@app.get("/api/imports/template.csv", tags=["imports"])
def get_import_template():
    """A CSV template: the column names + a few example rows copied from the reference file."""
    from aegis.config import ConfigError, load_app_settings

    s = _imports_settings()
    try:
        text = imports_view.template_csv(s, load_app_settings())
    except (ConfigError, OSError) as exc:
        raise _settings_error(exc) from None
    return Response(content=text.encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": 'attachment; filename="aegis_import_template.csv"'})


@app.get("/api/imports", tags=["imports"])
def get_imports() -> list[dict]:
    """Imported files, newest first (from their meta files)."""
    from aegis.config import ConfigError

    s = _imports_settings()
    try:
        return views.json_safe(imports_view.list_imports(s))
    except ConfigError as exc:
        raise _settings_error(exc) from None


@app.post("/api/imports", tags=["imports"])
async def post_import(request: Request, file: Optional[list[UploadFile]] = File(None),
                      uploaded_by: Optional[str] = Form(None), label: Optional[str] = Form(None)):
    """Import a CSV file (D-060): quick pre-checks only (empty, file type, size, encoding, columns),
    then the bytes are saved unchanged with a meta file (hash, rows, columns, who, when). 201.
    V2: one or several files with the same field name ``file``; BIS downloads (.zip or .csv) are
    converted by imports_view.save_upload (streamed from the upload's temporary file, in a thread)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from starlette.concurrency import run_in_threadpool

    from aegis.config import ConfigError, load_app_settings, load_profile
    from aegis.context import default_profile_path

    who, refused = _who(request)  # D-065: uploaded_by is ignored
    if refused:
        return refused
    s = _imports_settings()
    fields = []
    uploads = [f for f in (file or []) if f is not None and (f.filename or "").strip()]
    name = ", ".join(f.filename for f in uploads)
    if not uploads:
        fields.append({"field": "file", "message": "Please choose a file to import."})
    if fields:
        return _error(422, "Some values are missing or not valid.", fields=fields)
    try:
        profile = load_profile(default_profile_path(load_app_settings()))
        tz = ZoneInfo(profile.review.timezone)
        rec = await run_in_threadpool(imports_view.save_upload, [(f.filename, f.file) for f in uploads], who,
                                      (label or "").strip() or None, datetime.now(tz), s, profile)
    except imports_view.ImportRefused as exc:
        return _error(422, "The file cannot be imported.", fields=exc.fields)
    except ConfigError as exc:
        raise _settings_error(exc) from None
    log.info("Imported %s as %s by %s", name, rec["import_id"], who)
    return JSONResponse(status_code=201, headers={"Cache-Control": "no-store"}, content=views.json_safe(rec))


# ---- Who is signed in (D-065 endpoints kept for the interface; V2 D-076/D-078: accounts, api/accounts_api.py)
PASSCODE_GONE = ("The team passcode is no longer used: sign in with your AEGIS account; what you can do "
                 "depends on your roles.")


@app.get("/api/identity", tags=["identity"])
def get_identity(request: Request) -> dict:
    """Who is signed in on this browser: {signed_in, email} (the AEGIS account, D-076)."""
    email = identity.current(request)
    return {"signed_in": bool(email), "email": email}


class _IdentityBody(BaseModel):
    email: Any = None


@app.post("/api/identity", tags=["identity"])
def post_identity(body: _IdentityBody, request: Request):
    """Same as POST /api/auth/login (D-078): only an email an administrator added and left active."""
    return accounts_api.login_response(request, body.email)


@app.post("/api/identity/sign-out", tags=["identity"])
def post_identity_sign_out(request: Request):
    """Same as POST /api/auth/logout (kept for the interface)."""
    return accounts_api.logout_response(request)


# ---- Session state (public mode D-064; V2 D-076: roles instead of the team passcode)
@app.get("/api/session", tags=["session"])
def get_session(request: Request) -> dict:
    """What this visitor may do: public_mode, can_edit (signed in with at least one permission), banner,
    settings_changes_enabled, compare_available, passcode_set (always null), signed_in, email, roles,
    permissions, is_superadmin."""
    return public_mode.session_payload(request)


@app.post("/api/unlock", tags=["session"])
def post_unlock():
    """V2 (D-076): the team passcode is replaced by accounts and roles -> 410."""
    return _error(410, PASSCODE_GONE)


@app.post("/api/lock", tags=["session"])
def post_lock():
    """V2 (D-076): the team passcode is replaced by accounts and roles -> 410."""
    return _error(410, PASSCODE_GONE)


# ---- V2 accounts, roles and four-eyes approvals (D-076): mounted before the catch-all below
app.include_router(accounts_api.router)
app.include_router(persist_api.router)
app.include_router(approval_api.router)


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"],
               include_in_schema=False)
def api_not_found(rest: str, request: Request) -> JSONResponse:
    """Unknown /api address -> 404; known address with another method -> 405 (plain JSON)."""
    for route in accounts.all_routes(app):  # D-076: routers mounted by include_router too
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
