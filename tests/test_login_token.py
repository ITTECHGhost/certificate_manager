"""Login tokens (2026-11-29): the server knows which user calls; audit mode only logs."""
import sys
import types
from pathlib import Path
import importlib.util

import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

_API = Path(__file__).resolve().parents[1] / "certificate_manager_api"
sys.path.append(str(_API))
_spec = importlib.util.spec_from_file_location("api_main_for_tokens", _API / "main.py")
api_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(api_main)
import user_sessions  # noqa: E402

_seen = {}


@api_main.app.get("/zz-test/who")
def _who(request: Request):
    return {"user": request.state.user}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api_main, "_APP_KEYS", {"enforce": False, "apps": {}})
    monkeypatch.setattr(api_main, "_lookup_user",
                        lambda t: {"id": 7, "role": "user"} if t == "good" else None)
    monkeypatch.setattr(user_sessions, "ENFORCE", False)
    return TestClient(api_main.app)


def test_audit_mode_lets_a_call_without_token_through(client):
    r = client.get("/zz-test/who")
    assert r.status_code == 200 and r.json()["user"] is None


def test_good_token_tells_the_server_who_calls(client):
    r = client.get("/zz-test/who", headers={"Authorization": "Bearer good"})
    assert r.json()["user"] == {"id": 7, "role": "user"}


def test_enforce_refuses_missing_or_bad_token(client, monkeypatch):
    monkeypatch.setattr(user_sessions, "ENFORCE", True)
    assert client.get("/zz-test/who").status_code == 401
    assert client.get("/zz-test/who", headers={"Authorization": "Bearer bad"}).status_code == 401
    assert client.get("/zz-test/who", headers={"Authorization": "Bearer good"}).status_code == 200


def test_login_and_ping_need_no_token():
    assert api_main._token_exempt("/personnel/login") and api_main._token_exempt("/ping")
    assert api_main._token_exempt("/updates/version.json")
    assert not api_main._token_exempt("/students/search")


def test_password_of_another_user_refused_when_enforced(monkeypatch):
    from routers import personnel
    monkeypatch.setattr(user_sessions, "ENFORCE", True)
    req = types.SimpleNamespace(state=types.SimpleNamespace(user={"id": 7, "role": "user"}))
    with pytest.raises(HTTPException) as e:
        personnel.change_personnel_password(9, personnel.PasswordChangePayload(password="x"), req, conn=None)
    assert e.value.status_code == 403


# --- client side ------------------------------------------------------------------------
import api_client  # noqa: E402


class _R:
    def __init__(self, code, data=None):
        self.status_code, self._d, self.headers, self.content = code, data or {}, {}, b""

    def json(self):
        return self._d


@pytest.fixture
def fake_server(monkeypatch):
    calls = []
    state = {"valid": "T1"}

    class _S:
        def request(self, method, url, **k):
            auth = (k.get("headers") or {}).get("Authorization")
            calls.append((url.rsplit("/", 1)[-1], auth))
            if url.endswith("/personnel/login"):
                state["valid"] = "T2"
                return _R(200, {"id": 7, "token": "T2"})
            return _R(200 if auth == f"Bearer {state['valid']}" else 401)
    monkeypatch.setattr(api_client, "_session", lambda retry=True: _S())
    monkeypatch.setattr(api_client, "_prepare", lambda k: k)
    api_client.clear_login()
    yield calls
    api_client.clear_login()


def test_client_sends_the_token(fake_server):
    api_client.set_login("ali", "pw", "T1")
    assert api_client.get("https://srv:2030/students").status_code == 200
    assert fake_server == [("students", "Bearer T1")]


def test_expired_token_signs_in_quietly_and_resends(fake_server):
    api_client.set_login("ali", "pw", "OLD")
    assert api_client.get("https://srv:2030/students").status_code == 200
    assert [c[0] for c in fake_server] == ["students", "login", "students"]


def test_offline_login_gets_a_token_when_the_link_is_back(fake_server):
    api_client.set_login("ali", "pw")          # offline login: no token yet
    assert api_client.post("https://srv:2030/sp/write").status_code == 200
    assert fake_server[0][0] == "login" and fake_server[-1] == ("write", "Bearer T2")


# Sign-out must reach the server: it writes the «logout» activity row and cancels the token
# (seen 2026-12-14, DEV: no logout row, token stayed valid until it expired 12 h later).
def test_sign_out_tells_the_server_then_forgets(fake_server, monkeypatch):
    monkeypatch.setattr(api_client.api_config, "get_api_url", lambda: "https://srv:2030")
    api_client.set_login("ali", "pw", "T1")
    api_client.clear_login()
    assert fake_server == [("logout", "Bearer T1")]
    assert api_client._auth["token"] is None and api_client._auth["password"] is None


def test_sign_out_offline_still_forgets(monkeypatch):
    class _Down:
        def request(self, *a, **k):
            raise ConnectionError("server off")
    monkeypatch.setattr(api_client, "_session", lambda retry=True: _Down())
    monkeypatch.setattr(api_client, "_prepare", lambda k: k)
    monkeypatch.setattr(api_client.api_config, "get_api_url", lambda: "https://srv:2030")
    api_client.set_login("ali", "pw", "T1")
    api_client.clear_login()                      # must not raise
    assert api_client._auth["token"] is None and api_client._auth["username"] is None


def test_upload_stream_is_not_resent_after_401(fake_server):
    # SERVER laptop 2026-12-14: a 401 (wrong password) after a 137 MB update upload made the
    # client sign in again and resend the SAME, already read stream: Content-Length 137 MB,
    # no bytes; the server waited at «0.0 من 137.6 MB» and the client for 900 s.
    class _Stream:
        def read(self, size=-1):
            return b""
    api_client.set_login("ali", "pw", "OLD")
    resp = api_client.post("https://srv:2030/api/admin/server-update/upload", data=_Stream())
    assert resp.status_code == 401
    assert [c[0] for c in fake_server] == ["upload"]


def test_sign_out_without_token_sends_nothing(fake_server):
    api_client.set_login("ali", "pw")              # offline login, never got a token
    api_client.clear_login()
    assert fake_server == []
