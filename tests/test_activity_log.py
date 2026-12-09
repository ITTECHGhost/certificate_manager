"""User activity log (2026-12-09, migration 0016): sign-ins, failures, actions, refusals."""
import sys
import types
import importlib.util
from pathlib import Path

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

_API = Path(__file__).resolve().parents[1] / "certificate_manager_api"
sys.path.append(str(_API))
_spec = importlib.util.spec_from_file_location("api_main_for_activity", _API / "main.py")
api_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api_main)
import activity_log  # noqa: E402
import permission_guard as pg  # noqa: E402
import user_sessions  # noqa: E402


@api_main.app.post("/zz-act/students")
def _write(request: Request):
    return {"ok": True}


@api_main.app.get("/students/zz-act-list")
def _read(request: Request):
    return {"ok": True}


@pytest.fixture
def rows(monkeypatch):
    got = []

    def fake_log_later(event, request, user, detail=None, status=None):
        got.append({"event": event, "user": user["id"] if user else None, "path": request.url.path,
                    "detail": detail, "status": status, "host": request.headers.get("X-Client-Host")})

    monkeypatch.setattr(api_main, "_APP_KEYS", {"enforce": False, "apps": {}})
    monkeypatch.setattr(api_main, "_lookup_user",
                        lambda t: {"id": 7, "role": "user", "username": "ali"} if t == "good" else None)
    monkeypatch.setattr(api_main, "_log_later", fake_log_later)
    monkeypatch.setattr(user_sessions, "ENFORCE", False)
    return got


def _client():
    return TestClient(api_main.app)


H = {"Authorization": "Bearer good", "X-Client-Host": "PC-12"}


def test_write_records_user_pc_and_result(rows, monkeypatch):
    monkeypatch.setattr(api_main, "_check_perm", lambda *a, **k: None)
    assert _client().post("/zz-act/students", headers=H).status_code == 200
    assert rows == [{"event": "action", "user": 7, "path": "/zz-act/students", "detail": None,
                     "status": 200, "host": "PC-12"}]


def test_write_by_unknown_caller_is_still_recorded(rows):
    _client().post("/zz-act/students")
    assert rows[0]["event"] == "action" and rows[0]["user"] is None


def test_read_is_not_an_action(rows, monkeypatch):
    monkeypatch.setattr(api_main, "_check_perm", lambda *a, **k: None)
    _client().get("/students/zz-act-list", headers=H)
    assert rows == []


def test_enforced_refusal_is_recorded(rows, monkeypatch):
    monkeypatch.setattr(api_main, "_check_perm", lambda *a, **k: "لا تملك صلاحية")
    monkeypatch.setattr(pg, "required_for_route", lambda m, p: "students:create")
    assert _client().post("/zz-act/students", headers=H).status_code == 403
    assert rows[0]["event"] == "refused" and rows[0]["detail"] == "students:create"


def test_audit_mode_write_is_marked_would_be_refused(rows, monkeypatch):
    def audit(user, key, what, would=None, enforce=None):
        would.append(key)
    monkeypatch.setattr(api_main, "_check_perm", audit)
    monkeypatch.setattr(pg, "required_for_route", lambda m, p: "students:create")
    assert _client().post("/zz-act/students", headers=H).status_code == 200
    assert rows[0]["event"] == "audit_refused" and "students:create" in rows[0]["detail"]


def test_read_without_view_right_logged_once_a_day(rows, monkeypatch):
    def audit(user, key, what, would=None, enforce=None):
        would.append(key)
    monkeypatch.setattr(api_main, "_check_perm", audit)
    monkeypatch.setattr(api_main, "_read_audit_seen", set())
    c = _client()
    c.get("/students/zz-act-list", headers=H)
    c.get("/students/zz-act-list", headers=H)
    assert [r["event"] for r in rows] == ["audit_refused"]


def test_read_mapping_skips_shared_lookups():
    assert pg.required_for_read("GET", "/students/5") == "students:view"
    assert pg.required_for_read("GET", "/api/issued-doc-files/3") == "issued_certs:view"
    assert pg.required_for_read("GET", "/departments") is None
    assert pg.required_for_read("GET", "/courses") is None
    assert pg.required_for_read("POST", "/students") is None


# --- sign-in rows -----------------------------------------------------------------------
from routers import personnel  # noqa: E402


@pytest.fixture
def recorded(monkeypatch):
    got = []
    monkeypatch.setattr(activity_log, "record_request",
                        lambda conn, event, request, **kw: got.append((event, kw)) or True)
    monkeypatch.setattr(user_sessions, "issue", lambda *a, **k: "tok")
    return got


_REQ = types.SimpleNamespace(client=types.SimpleNamespace(host="10.0.0.5"), headers={})


def test_successful_login_is_recorded(recorded, monkeypatch):
    monkeypatch.setattr(personnel, "_authenticate_user", lambda c, u, p: {"id": 3})
    personnel.authenticate_personnel(personnel.LoginPayload(username="ali", password_hash="x"), _REQ, conn=None)
    assert recorded == [("login", {"personnel_id": 3, "username": "ali", "status": 200})]


def test_failed_login_is_recorded_without_password(recorded, monkeypatch):
    monkeypatch.setattr(personnel, "_authenticate_user", lambda c, u, p: None)
    monkeypatch.setattr(personnel, "_is_disabled_with_right_password", lambda c, u, p: False)
    with pytest.raises(HTTPException):
        personnel.authenticate_personnel(personnel.LoginPayload(username="ali", password_hash="secret"),
                                         _REQ, conn=None)
    event, kw = recorded[0]
    assert event == "login_failed" and kw["username"] == "ali" and "secret" not in str(kw)


# --- the log itself ---------------------------------------------------------------------
class _Cur:
    def __init__(self, sink):
        self.sink = sink

    def execute(self, sql, args=None):
        if "INSERT" in sql and self.sink.get("fail"):
            raise RuntimeError("Table 'user_activity' doesn't exist")
        self.sink.setdefault("sql", []).append((sql, args))

    def close(self):
        pass


class _Conn:
    def __init__(self, fail=False):
        self.sink = {"fail": fail}

    def cursor(self, **_kw):
        return _Cur(self.sink)

    def commit(self):
        self.sink["committed"] = True

    def rollback(self):
        self.sink["rolled_back"] = True


def test_record_writes_and_commits():
    c = _Conn()
    assert activity_log.record(c, "login", personnel_id=3, username="ali", ip="10.0.0.5")
    assert c.sink["committed"] and "INSERT INTO user_activity" in c.sink["sql"][0][0]


def test_record_before_migration_never_raises():
    c = _Conn(fail=True)
    assert activity_log.record(c, "login") is False and c.sink["rolled_back"]


def test_no_route_edits_or_deletes_the_log():
    for route in api_main.app.routes:
        if "activity" in getattr(route, "path", ""):
            assert getattr(route, "methods", set()) <= {"GET", "HEAD"}, route.path


def test_admin_only(monkeypatch):
    from routers import settings
    req = types.SimpleNamespace(state=types.SimpleNamespace(user={"id": 7, "role": "user"}))
    with pytest.raises(HTTPException) as e:
        settings.list_user_activity(req, conn=None)
    assert e.value.status_code == 403
