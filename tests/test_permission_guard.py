"""Server action rights: which permission each write needs, and audit vs enforce."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "certificate_manager_api"))
import permission_guard as pg  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_rights_cache(monkeypatch):
    monkeypatch.setattr(pg, "RIGHTS_TTL", 0)   # each test's fake grants must be read again


def test_route_mapping():
    assert pg.required_for_route("GET", "/students/5") is None
    assert pg.required_for_route("POST", "/students") == "students:create"
    assert pg.required_for_route("PUT", "/students/5") == "students:edit"
    assert pg.required_for_route("DELETE", "/graduation-orders/3") == "orders:delete"
    assert pg.required_for_route("POST", "/api/official-rankings") == "rankings:create"
    assert pg.required_for_route("DELETE", "/api/issued-doc-files/4/9") == "issued_certs:delete"
    assert pg.required_for_route("POST", "/api/issued-doc-files/4") == "issued_certs:archive"
    assert pg.required_for_route("POST", "/certificates") == "certificates:issue"
    assert pg.required_for_route("POST", "/api/login") is None
    assert pg.required_for_route("POST", "/api/feedback") is None


def test_grade_edit_under_api_prefix_is_checked():
    # 2026-12-15 DEV audit: PUT /api/enrollments/{id} (grade edit) matched no rule at all
    assert pg.required_for_route("PUT", "/api/enrollments/7") == "students:edit"
    assert pg.required_for_route("PUT", "/enrollments/7") == "students:edit"
    assert pg.required_for_read("GET", "/api/enrollments/7") == "students:view"


def test_sp_mapping():
    assert pg.required_for_sp("DeleteStudent") == "students:delete"
    assert pg.required_for_sp("InsertGraduationOrder") == "orders:create"
    assert pg.required_for_sp("UpdateDepartment") == "departments:edit"
    assert pg.required_for_sp("GetStudents") is None


class _Cur:
    def __init__(self, rows):
        self.rows, self.last = rows, None

    def execute(self, sql, args=None):
        self.last = sql

    def fetchone(self):
        if "personnel_role" in self.last:
            return {"personnel_role": "user"}
        if "user_roles" in self.last:
            return {"role_id": "auditor"}
        if "FROM roles" in self.last:
            return {"allowed_actions": '["students:view"]'}
        return None

    def fetchall(self):
        return [{"permission_key": k} for k in self.rows]

    def close(self):
        pass


class _Conn:
    def __init__(self, grants):
        self.grants = grants

    def cursor(self, **_kw):
        return _Cur(self.grants)


def test_audit_allows_enforce_refuses(monkeypatch):
    user = {"id": 7}
    monkeypatch.setattr(pg, "ENFORCE", False)
    assert pg.check(_Conn([]), user, "students:delete", "x") is None
    monkeypatch.setattr(pg, "ENFORCE", True)
    assert pg.check(_Conn([]), user, "students:delete", "x")
    assert pg.check(_Conn(["students:delete"]), user, "students:delete", "x") is None
    assert pg.check(_Conn([]), user, "students:view", "x") is None      # from the role
    assert pg.check(_Conn([]), None, "students:delete", "x") is None    # unknown caller: token guard's job
