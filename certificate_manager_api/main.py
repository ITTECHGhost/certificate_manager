"""Certificate Manager API: the FastAPI app, its startup, the app-key guard and the routers.

uvicorn runs `main:app` with this folder as the working directory. Every route lives in
routers/*.py; the include order below is the order requests are matched in, and
tests/snapshots/api_routes.json pins it.
"""
import os
import sys
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

# Add project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Configure logger
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing database on server startup...")
    try:
        from db import init_db
        init_db()
        logger.info("Database initialization successful.")
    except Exception as e:
        logger.error(f"Failed to initialize database on startup: {e}")
    try:  # order pages saved inside the database by 2.4.0 become files (2.5.0)
        from deps import get_db as _get_db
        from routers.order_images import move_blobs_to_files
        _gen = _get_db()
        _conn = next(_gen)
        try:
            move_blobs_to_files(_conn)
        finally:
            _gen.close()
    except Exception as e:
        logger.warning(f"Order images were not moved to files yet: {e}")
    try:  # the server-update task must exist and be on (2.6.7): fix it without commands on the server
        from routers.server_update import auto_repair
        auto_repair(force=True)
    except Exception as e:
        logger.warning(f"Server update task check skipped: {e}")
    yield


app = FastAPI(title="Certificate Manager API", lifespan=lifespan)

# Compress JSON answers (lists shrink ~5-10x): on a slow link between a laptop and the server
# this is most of the waiting time. Files (updates, images, archive, templates) are already
# compressed or streamed, so they are left alone. requests decodes gzip on its own.
from starlette.middleware.gzip import GZipMiddleware  # noqa: E402

_NO_GZIP_PARTS = ("update", "image", "file", "template", "download", "backup")


class _JsonGZip:
    def __init__(self, inner_app):
        self.plain = inner_app
        self.gzip = GZipMiddleware(inner_app, minimum_size=1024)

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").lower() if scope.get("type") == "http" else ""
        if not path or any(p in path for p in _NO_GZIP_PARTS):
            return await self.plain(scope, receive, send)
        return await self.gzip(scope, receive, send)


app.add_middleware(_JsonGZip)
# GET /students/search was registered on this first-included router; it lives in routers/students.py
from routers.students import search_router as router  # noqa: E402
app.include_router(router)


# ---------------------------------------------------------------------------
# Application keys: FastAPI guards the database per PROGRAM, not per user.
# app_keys.json (next to this file, never in git):
#   {"enforce": false, "apps": {"certificate_manager": "<secret key>"}}
# enforce=false -> audit mode: requests without a valid key are logged, not blocked.
# enforce=true  -> requests without a valid X-App-Key header get 401.
# ---------------------------------------------------------------------------
import json as _json
import secrets as _secrets
from fastapi import Request
from fastapi.responses import JSONResponse

APP_KEYS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_keys.json")
# Reachable without a key: the connectivity check only
APP_KEY_EXEMPT_PATHS = {"/ping", "/api/ca-cert"}


def _load_app_keys() -> dict:
    try:
        # utf-8-sig: also accepts a file saved by Notepad/PowerShell with a byte-order mark
        with open(APP_KEYS_FILE, "r", encoding="utf-8-sig") as f:
            data = _json.load(f)
        apps = {str(k): str(v) for k, v in (data.get("apps") or {}).items() if v}
        return {"enforce": bool(data.get("enforce", False)), "apps": apps}
    except FileNotFoundError:
        return {"enforce": False, "apps": {}}
    except Exception as exc:
        logger.error(f"Could not read {APP_KEYS_FILE}: {exc}")
        return {"enforce": False, "apps": {}}


_APP_KEYS = _load_app_keys()
_audit_seen: set = set()
logger.info(
    f"App keys: {len(_APP_KEYS['apps'])} program(s) registered, "
    f"mode={'ENFORCE' if _APP_KEYS['enforce'] else 'audit (not blocking)'}"
)


@app.middleware("http")
async def app_key_guard(request: Request, call_next):
    if request.url.path not in APP_KEY_EXEMPT_PATHS and _APP_KEYS["apps"]:
        sent = request.headers.get("X-App-Key", "")
        app_name = next((name for name, key in _APP_KEYS["apps"].items()
                         if sent and _secrets.compare_digest(sent, key)), None)
        if app_name is None:
            if _APP_KEYS["enforce"]:
                return JSONResponse(status_code=401, content={"detail": "Missing or invalid application key"})
            client = request.client.host if request.client else "?"
            if client not in _audit_seen:  # one warning per client address
                _audit_seen.add(client)
                logger.warning(f"[app-key audit] {client} called {request.url.path} without a valid X-App-Key "
                               f"(allowed in audit mode; would be blocked when enforce=true)")
        else:
            request.state.app_name = app_name
    return await call_next(request)

# ---------------------------------------------------------------------------
# Login tokens (user_sessions.py): the server knows WHICH USER calls.
# app_keys.json "token_enforce": false -> calls without a valid token are logged once per
# address and path, true -> 401. Login, ping, CA cert, update/template downloads are exempt.
# ---------------------------------------------------------------------------
import user_sessions as _us  # noqa: E402
from starlette.concurrency import run_in_threadpool  # noqa: E402

_us.ENFORCE = bool(_json.load(open(APP_KEYS_FILE, encoding="utf-8-sig")).get("token_enforce", False))     if os.path.exists(APP_KEYS_FILE) else False
import permission_guard as _pg  # noqa: E402
_pg.ENFORCE = bool(_json.load(open(APP_KEYS_FILE, encoding="utf-8-sig")).get("permission_enforce", False))     if os.path.exists(APP_KEYS_FILE) else False
_pg.UNIT_ENFORCE = bool(_json.load(open(APP_KEYS_FILE, encoding="utf-8-sig")).get("unit_enforce", False))     if os.path.exists(APP_KEYS_FILE) else False
_pg.READ_ENFORCE = bool(_json.load(open(APP_KEYS_FILE, encoding="utf-8-sig")).get("permission_enforce_reads", False))     if os.path.exists(APP_KEYS_FILE) else False
import activity_log as _al  # noqa: E402
import asyncio as _asyncio  # noqa: E402
import re as _re  # noqa: E402
from datetime import date as _date  # noqa: E402
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
# sign-in/out are logged by their own routes; the rest are not user actions
_NOT_ACTIONS = _re.compile(r"^/(api/)?(login|logout)$|^/personnel/login$|^/ping|^/health")
_read_audit_seen: set = set()   # (user, key, day): one «audit_refused» row per day for reads
TOKEN_EXEMPT_PATHS = APP_KEY_EXEMPT_PATHS | {"/api/login", "/personnel/login", "/api/logout", "/health/db"}
_token_audit_seen: set = set()


def _token_exempt(path: str) -> bool:
    return path in TOKEN_EXEMPT_PATHS or path.endswith("version.json") or "/download" in path         or path.endswith("/manifest")


def _lookup_user(token: str):
    gen = get_db()
    conn = next(gen)
    try:
        return _us.lookup(conn, token)
    finally:
        gen.close()


@app.middleware("http")
async def user_token_guard(request: Request, call_next):
    request.state.user = None
    path = request.url.path
    if not _token_exempt(path):
        token = _us.bearer(request)
        user = await run_in_threadpool(_lookup_user, token) if token else None
        if user is None:
            if _us.ENFORCE:
                return JSONResponse(status_code=401, content={"detail": "Sign in again (missing or expired login)"})
            client = request.client.host if request.client else "?"
            key = (client, path.split("/")[1] if "/" in path else path)
            if key not in _token_audit_seen:
                _token_audit_seen.add(key)
                logger.warning(f"[token audit] {client} called {path} without a valid login token "
                               f"(allowed; would be refused when token_enforce=true)")
        request.state.user = user
        request.state.perm_audit = []
        need = _pg.required_for_route(request.method, path)
        read_need = None if need else _pg.required_for_read(request.method, path)
        if (need or read_need) and user:
            refused = await run_in_threadpool(
                _check_perm, user, need or read_need, f"{request.method} {path}",
                request.state.perm_audit, None if need else _pg.READ_ENFORCE)
            if refused:
                _log_later("refused", request, user, detail=need or read_need, status=403)
                return JSONResponse(status_code=403, content={"detail": refused})
    response = await call_next(request)
    _log_activity(request, response.status_code)
    return response


def _log_later(event, request, user, detail=None, status=None):
    """Write one activity row on a worker thread without holding the response back."""
    kw = {"personnel_id": user["id"] if user else None,
          "username": user.get("username") if user else None, "detail": detail, "status": status}
    try:
        _asyncio.get_running_loop().run_in_executor(None, lambda: _al.record_new_conn(get_db, event, request, **kw))
    except Exception as exc:
        logger.warning(f"Activity not queued: {exc}")


def _log_activity(request, status_code: int) -> None:
    path = request.url.path
    user = getattr(request.state, "user", None)
    audit = getattr(request.state, "perm_audit", None) or []
    detail = getattr(request.state, "activity_detail", None)
    if request.method in _WRITE_METHODS:
        if _NOT_ACTIONS.search(path) or _token_exempt(path):
            return
        if status_code == 403:
            event = "refused"
        elif audit:
            event = "audit_refused"
            detail = "; ".join(filter(None, [detail, "would be refused: " + ", ".join(audit)]))
        else:
            event = "action"
        _log_later(event, request, user, detail=detail, status=status_code)
    elif audit and user:
        mark = (user["id"], audit[0], _date.today())
        if mark not in _read_audit_seen:
            _read_audit_seen.add(mark)
            _log_later("audit_refused", request, user, detail="would be refused: " + audit[0], status=status_code)


# Counts the bytes of a server-update upload as they arrive (outermost, so nothing before it
# can hold the body back unseen); state shown by /api/admin/server-update/status.
from upload_watch import UploadWatch  # noqa: E402
app.add_middleware(UploadWatch)


def _check_perm(user, key, what, would_refuse=None, enforce=None):
    gen = get_db()
    conn = next(gen)
    try:
        return _pg.check(conn, user, key, what, would_refuse, enforce)
    finally:
        gen.close()


# Database configuration, the connection pool and the shared helpers live in deps.py.
# They are re-imported here so `from main import get_db` (routers/bulk_import.py) keeps working.
from deps import (  # noqa: E402,F401
    DB_HOST, DB_USER, DB_PASSWORD, DB_NAME, get_db, decode_db_value,
    execute_sp_fetchall, execute_sp_fetchone, table_has_updated_at, _require_admin,
    _set_must_change_password, STATUS_STR_TO_INT, result_status_code,
)


try:
    from routers.bulk_import import router as bulk_import_router
    app.include_router(bulk_import_router)
except ImportError:
    try:
        from certificate_manager_api.routers.bulk_import import router as bulk_import_router
        app.include_router(bulk_import_router)
    except Exception as e:
        logger.warning(f"Could not load bulk_import_router: {e}")

try:
    from routers.updates import router as updates_router
    app.include_router(updates_router)
except ImportError:
    try:
        from certificate_manager_api.routers.updates import router as updates_router
        app.include_router(updates_router)
    except Exception as e:
        logger.warning(f"Could not load updates_router: {e}")

try:
    from routers.templates import router as templates_router
    app.include_router(templates_router)
except ImportError:
    try:
        from certificate_manager_api.routers.templates import router as templates_router
        app.include_router(templates_router)
    except Exception as e:
        logger.warning(f"Could not load templates_router: {e}")


# ---------------------------------------------------------------------------
# The routes, in the order they were registered before the split
# ---------------------------------------------------------------------------
from routers.system import router as system_router  # noqa: E402
from routers.sync import router as sync_router, batch_router as sync_batch_router  # noqa: E402
from routers.students import router as students_router  # noqa: E402
from routers.departments import router as departments_router  # noqa: E402
from routers.study_systems import router as study_systems_router  # noqa: E402
from routers.courses import router as courses_router  # noqa: E402
from routers.personnel import router as personnel_router  # noqa: E402
from routers.academic import router as academic_router  # noqa: E402
from routers.graduation import router as graduation_router  # noqa: E402
from routers.settings import router as settings_router  # noqa: E402
from routers.certificates import router as certificates_router  # noqa: E402
from routers.thesis import router as thesis_router  # noqa: E402
from routers.dashboard import router as dashboard_router  # noqa: E402
from routers.study_routines import router as study_routines_router  # noqa: E402
from routers.issued_certificates import router as issued_certificates_router  # noqa: E402
from routers.server_update import router as server_update_router  # noqa: E402
from routers.order_images import router as order_images_router  # noqa: E402
from routers.reports import router as reports_router  # noqa: E402
from routers.official_rankings import router as official_rankings_router  # noqa: E402
from routers.ranking_images import router as ranking_images_router  # noqa: E402
from routers.feedback_images import router as feedback_images_router  # noqa: E402
from routers.issued_doc_files import router as issued_doc_files_router  # noqa: E402
from routers.feedback import router as feedback_router  # noqa: E402
from routers.units import router as units_router  # noqa: E402

app.include_router(system_router)               # /ping /health/db /sp/* /replica/* /table-count/* /admin/*
app.include_router(sync_router)                 # POST /sync
app.include_router(students_router)             # /students/* /api/students/*
app.include_router(departments_router)          # /departments/*
app.include_router(study_systems_router)        # /study-systems/*
app.include_router(courses_router)              # /courses/* /api/courses/*
app.include_router(personnel_router)            # /personnel/* /api/login /api/logout /permissions /roles /user-roles
app.include_router(academic_router)             # /academic-periods/* /api/periods/* /enrollments/*
app.include_router(graduation_router)           # /graduation-orders/* /orders/*
app.include_router(settings_router)             # /settings/* /api/user/appearance*
app.include_router(certificates_router)         # /certificates/* /lookups/*
app.include_router(thesis_router)               # /thesis/* /supervisors/*
app.include_router(dashboard_router)            # /api/dashboard/*
app.include_router(study_routines_router)       # /study-routines/* /api/study-routine*
app.include_router(issued_certificates_router)  # /issued-certificates/* /certificate-numbers/*
app.include_router(sync_batch_router)           # POST /sync (shadowed) and POST /api/sync
app.include_router(server_update_router)        # /api/admin/server-update/* (upload, status, cancel)
app.include_router(order_images_router)         # /orders/{id}/images*
app.include_router(reports_router)              # /api/reports/*
app.include_router(official_rankings_router)    # /api/official-rankings/*
app.include_router(ranking_images_router)       # /api/official-rankings/{id}/images*
app.include_router(feedback_images_router)      # /api/feedback/{id}/images* (0014)
app.include_router(issued_doc_files_router)     # /api/issued-doc-files/*
app.include_router(feedback_router)             # /api/feedback/*
app.include_router(units_router)                # /units /personnel/{id}/units (0017)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=2030)
