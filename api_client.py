# =============================================================================
# api_client.py — Shared HTTP client for every call to the FastAPI server
#
# One place for: connection reuse (keep-alive), HTTPS verification with the
# college CA, the application key header, and safe automatic retries.
# Use api_client.get/post/put/patch/delete exactly like requests.get/... .
# =============================================================================

import socket
import threading

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import api_config

APP_NAME = "certificate_manager"
try:
    from app_version import APP_VERSION
except Exception:
    APP_VERSION = ""
# PC name and version go into the server's activity log (activity_log.py) with every call
CLIENT_HOST = (socket.gethostname() or "")[:100]

# One Session per thread: requests.Session is not guaranteed thread-safe, and
# NiceGUI runs network calls on several worker threads.
_local = threading.local()


def _build_session() -> requests.Session:
    session = requests.Session()
    # Retry only when the connection could not be made, or for idempotent methods
    # (GET/PUT/DELETE...). POST is never retried, so a write is never sent twice.
    retry = Retry(total=2, connect=2, read=1, status=0, backoff_factor=0.2, raise_on_status=False)
    adapter = HTTPAdapter(max_retries=retry, pool_connections=4, pool_maxsize=8)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def _session(retry: bool = True) -> requests.Session:
    name = "session" if retry else "session_no_retry"
    session = getattr(_local, name, None)
    if session is None:
        session = _build_session() if retry else requests.Session()
        setattr(_local, name, session)
    return session


def _prepare(kwargs: dict) -> dict:
    settings = api_config.get_client_settings()
    headers = dict(kwargs.pop("headers", None) or {})
    headers.setdefault("X-App-Name", APP_NAME)
    headers.setdefault("X-Client-Host", CLIENT_HOST.encode("ascii", "ignore").decode() or "?")
    headers.setdefault("X-App-Version", APP_VERSION)
    if settings["app_key"]:
        headers.setdefault("X-App-Key", settings["app_key"])
    kwargs["headers"] = headers
    kwargs.setdefault("verify", settings["verify"])
    return kwargs


# --- Login token (server: user_sessions.py). Kept in memory only, never on disk. -----------
# The password typed at login is also kept in memory so that, after an offline login or
# when the server says the token expired, the client signs in again quietly (once a minute
# at most) before the call — offline work and the upload queue keep working.
_auth = {"token": None, "username": None, "password": None, "next_try": 0.0}
_auth_lock = threading.Lock()
_LOGIN_PATHS = ("/personnel/login", "/api/login", "/api/logout", "/ping", "/api/ca-cert")


def set_login(username, password, token=None) -> None:
    with _auth_lock:
        _auth.update(username=username, password=password, token=token, next_try=0.0)


def clear_login() -> None:
    """Sign out: tell the server (it logs «logout» and cancels the token), then forget.
    One short try only; offline or a server error still signs out at once on this PC."""
    with _auth_lock:
        token = _auth["token"]
        _auth.update(token=None, username=None, password=None, next_try=0.0)
    if not token:
        return
    try:
        _session(False).request("POST", api_config.get_api_url().rstrip("/") + "/api/logout",
                                timeout=(2.0, 3.0),
                                **_prepare({"headers": {"Authorization": f"Bearer {token}"}}))
    except Exception:
        pass


def _quiet_login(base: str) -> None:
    """Get a fresh token with the remembered password; failures wait a minute."""
    import time
    with _auth_lock:
        if not _auth["username"] or time.time() < _auth["next_try"]:
            return
        _auth["next_try"] = time.time() + 60
        user, pw = _auth["username"], _auth["password"]
    try:
        r = _session(False).request("POST", base + "/personnel/login",
                                    json={"username": user, "password_hash": pw},
                                    timeout=(3.0, 10.0), **_prepare({}))
        token = r.json().get("token") if r.status_code == 200 else None
    except Exception:
        token = None
    if token:
        with _auth_lock:
            _auth.update(token=token, next_try=0.0)


def _with_token(url: str, kwargs: dict) -> None:
    from urllib.parse import urlsplit
    parts = urlsplit(url)
    if parts.path.endswith(_LOGIN_PATHS):
        return
    if not _auth["token"] and _auth["username"]:
        _quiet_login(f"{parts.scheme}://{parts.netloc}")
    if _auth["token"]:
        headers = dict(kwargs.get("headers") or {})
        headers.setdefault("Authorization", f"Bearer {_auth['token']}")
        kwargs["headers"] = headers


def request(method: str, url: str, **kwargs) -> requests.Response:
    """Send with the login token; on 401 (token expired) sign in quietly once and resend."""
    _with_token(url, kwargs)
    resp = _request(method, url, **dict(kwargs))
    # A streamed body (server-update upload) is used up by the first send: never resend it,
    # or the server waits for bytes that never come. The 401 reaches the caller as it is.
    one_shot = hasattr(kwargs.get("data"), "read")
    if resp.status_code == 401 and not one_shot and _auth["token"] and "Authorization" in (kwargs.get("headers") or {}):
        with _auth_lock:
            if kwargs["headers"]["Authorization"] == f"Bearer {_auth['token']}":
                _auth.update(token=None, next_try=0.0)
        kwargs["headers"].pop("Authorization", None)
        _with_token(url, kwargs)
        if "Authorization" in kwargs["headers"]:
            resp = _request(method, url, **kwargs)
    return resp


def _request(method: str, url: str, **kwargs) -> requests.Response:
    """Send a request to the API through this thread's shared session.
    A request slower than SLOW_SECONDS (or one that fails) is written to the system log with
    its time and size, so a slow laptop's log shows where the waiting goes."""
    import time
    retry = kwargs.pop("retry", True)   # retry=False: one attempt only (the online check)
    t0 = time.perf_counter()
    try:
        resp = _session(retry).request(method, url, **_prepare(kwargs))
    except Exception as exc:
        _log_timing(method, url, time.perf_counter() - t0, f"failed: {type(exc).__name__}")
        raise
    took = time.perf_counter() - t0
    if took >= SLOW_SECONDS:
        size = resp.headers.get("Content-Length") or len(resp.content or b"")
        _log_timing(method, url, took, f"{resp.status_code}, {size} bytes")
    return resp


SLOW_SECONDS = 2.0


def _log_timing(method: str, url: str, took: float, what: str) -> None:
    try:
        from urllib.parse import urlsplit
        from utils.logger import log_system
        log_system(f"Slow API call {took:.1f}s {method} {urlsplit(url).path} ({what})", "WARNING")
    except Exception:
        pass


def get(url: str, **kwargs) -> requests.Response:
    return request("GET", url, **kwargs)


def post(url: str, **kwargs) -> requests.Response:
    return request("POST", url, **kwargs)


def put(url: str, **kwargs) -> requests.Response:
    return request("PUT", url, **kwargs)


def patch(url: str, **kwargs) -> requests.Response:
    return request("PATCH", url, **kwargs)


def delete(url: str, **kwargs) -> requests.Response:
    return request("DELETE", url, **kwargs)
