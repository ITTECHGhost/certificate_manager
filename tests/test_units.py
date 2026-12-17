"""Units (0017, 2026-12-15): Student Affairs / Certificates split. Plan: docs/plans/split_student_affairs.md"""
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "certificate_manager_api"))

import permission_guard as pg  # noqa: E402
from routers.units import UnitsPayload, get_person_units, set_person_units  # noqa: E402
from nicegui_ui.units import SCREEN_UNIT, hidden_screens  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(pg, "RIGHTS_TTL", 0)
    monkeypatch.setattr(pg, "ENFORCE", False)
    monkeypatch.setattr(pg, "UNIT_ENFORCE", False)
    pg._seen.clear()


# --- fake DB -----------------------------------------------------------------
class _Cur:
    def __init__(self, conn):
        self.conn, self.last = conn, ""

    def execute(self, sql, params=None):
        self.last = sql
        self.conn.sql.append((sql, params))
        if self.conn.no_table and "units" in sql:
            raise RuntimeError("Table 'personnel_units' doesn't exist")

    def fetchone(self):
        if "personnel_role" in self.last:
            return {"personnel_role": "user"}
        if "FROM personnel WHERE" in self.last:
            return {"id": 7}
        return None   # no user_roles / roles row

    def fetchall(self):
        if "FROM personnel_permissions" in self.last:
            return [{"permission_key": k} for k in self.conn.grants]
        if "FROM units WHERE" in self.last:
            return [{"id": 1, "code": "student_affairs"}, {"id": 2, "code": "certificates"}]
        if "pu.id" in self.last:
            return self.conn.current
        if "personnel_units" in self.last:
            return [{"code": c, "is_unit_admin": 0} for c in self.conn.units]
        return []

    def close(self):
        pass


class _Conn:
    def __init__(self, grants=(), units=(), current=(), no_table=False):
        self.grants, self.units, self.current = list(grants), list(units), list(current)
        self.no_table, self.sql, self.commits, self.rollbacks = no_table, [], 0, 0

    def cursor(self, **_kw):
        return _Cur(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


USER = {"id": 7}


def _forget():
    pg.forget_user(7)


# --- server check --------------------------------------------------------------
def test_unit_of_keys():
    assert pg.unit_for_key("orders:edit") == "certificates"
    assert pg.unit_for_key("certificates:issue") == "certificates"
    assert pg.unit_for_key("issued_certs:archive") == "certificates"
    assert pg.unit_for_key("reports:view") == "student_affairs"
    assert pg.unit_for_key("students:edit") is None      # shared
    assert pg.unit_for_key("courses:create") is None     # shared
    assert pg.unit_for_key(None) is None


def test_other_unit_audit_then_enforce(monkeypatch):
    conn = _Conn(grants=["orders:edit"], units=["student_affairs"])
    audit = []
    _forget()
    assert pg.check(conn, USER, "orders:edit", "x", audit) is None   # audit: allowed, noted
    assert audit == ["unit:certificates"]
    monkeypatch.setattr(pg, "UNIT_ENFORCE", True)
    _forget()
    assert pg.check(conn, USER, "orders:edit", "x")                  # refused
    _forget()
    assert pg.check(conn, USER, "orders:edit", "x", enforce=False) is None   # reads while read-enforce is off


def test_own_unit_and_shared_pass(monkeypatch):
    monkeypatch.setattr(pg, "UNIT_ENFORCE", True)
    _forget()
    assert pg.check(_Conn(grants=["orders:edit"], units=["certificates"]), USER, "orders:edit", "x") is None
    _forget()
    assert pg.check(_Conn(grants=["students:edit"], units=["certificates"]), USER, "students:edit", "x") is None
    _forget()
    both = _Conn(grants=["reports:view", "orders:edit"], units=["certificates", "student_affairs"])
    assert pg.check(both, USER, "reports:view", "x") is None
    assert pg.check(both, USER, "orders:edit", "x") is None


def test_no_units_table_means_no_unit_check(monkeypatch):
    monkeypatch.setattr(pg, "UNIT_ENFORCE", True)
    _forget()
    assert pg.check(_Conn(grants=["orders:edit"], no_table=True), USER, "orders:edit", "x") is None


def test_sp_and_sync_keys_reach_unit_check():
    # /sp/write and /sync call pg.check with these keys, so the unit check covers them too
    assert pg.unit_for_key(pg.required_for_sp("UpdateGraduationOrder")) == "certificates"
    assert pg.unit_for_key(pg.required_for_route("POST", "/certificates")) == "certificates"
    assert pg.unit_for_key(pg.required_for_read("GET", "/api/reports/x")) == "student_affairs"


# --- client sidebar ----------------------------------------------------------------
def test_client_screens_match_server_units():
    screen_area = {"orders": "orders", "certificate": "certificates", "issued_certs": "issued_certs",
                   "reports": "reports", "student_ids": "student_ids"}
    assert set(SCREEN_UNIT) == set(screen_area)
    for screen, area in screen_area.items():
        assert SCREEN_UNIT[screen] == pg.AREA_UNIT[area]


def test_hidden_screens():
    assert hidden_screens(None) == set()                                     # offline / old server
    assert hidden_screens({"enabled": False}) == set()                       # 0017 not run
    assert hidden_screens({"enabled": True, "units": []}) == set()           # not assigned yet, audit
    assert hidden_screens({"enabled": True, "enforce": True, "units": []}) == set(SCREEN_UNIT)
    assert hidden_screens({"enabled": True, "units": ["student_affairs"]}) == {"orders", "certificate", "issued_certs"}
    assert hidden_screens({"enabled": True, "units": ["certificates"]}) == {"reports", "student_ids"}
    assert hidden_screens({"enabled": True, "units": ["certificates", "student_affairs"]}) == set()


# --- routes ------------------------------------------------------------------------
def _req(user):
    return SimpleNamespace(state=SimpleNamespace(user=user))


def _writes(conn):
    return [s for s, _ in conn.sql if s.lstrip().startswith(("UPDATE", "INSERT", "DELETE"))]


def test_get_units_without_table():
    assert get_person_units(7, _Conn(no_table=True))["enabled"] is False
    assert get_person_units(7, _Conn(units=["certificates"]))["units"] == ["certificates"]


def test_set_units_needs_personnel_manage():
    conn = _Conn(grants=[])
    _forget()
    with pytest.raises(HTTPException) as e:
        set_person_units(7, UnitsPayload(units=["certificates"]), _req(USER), conn)
    assert e.value.status_code == 403 and not _writes(conn)


def test_set_units_soft_deletes_and_adds_in_one_commit():
    conn = _Conn(grants=["personnel:manage"],
                 current=[{"id": 11, "code": "student_affairs", "is_unit_admin": 0}])
    _forget()
    out = set_person_units(7, UnitsPayload(units=["certificates"]), _req(USER), conn)
    w = _writes(conn)
    assert out["units"] == ["certificates"] and conn.commits == 1
    assert any("SET deleted_at = NOW()" in s for s in w)
    assert any(s.startswith("INSERT INTO personnel_units") for s in w)
    assert not any(s.startswith("DELETE") for s in w)


def test_set_units_unknown_code_rolls_back():
    conn = _Conn(grants=["personnel:manage"])
    _forget()
    with pytest.raises(HTTPException) as e:
        set_person_units(7, UnitsPayload(units=["finance"]), _req(USER), conn)
    assert e.value.status_code == 422 and conn.commits == 0 and not _writes(conn)


# --- migration -----------------------------------------------------------------------
def test_migration_0017_mysql57_and_rollback():
    sql = (ROOT / "sql" / "migrations" / "0017_units.sql").read_text(encoding="utf-8")
    code = "\n".join(l.split("--")[0] for l in sql.splitlines())
    assert not re.search(r"\bWITH\b|OVER\s*\(|JSON_TABLE|ADD COLUMN IF NOT EXISTS", code, re.I)
    assert "active_key" in code and "uq_personnel_units_active" in code
    assert (ROOT / "sql" / "fixes" / "rollback_0017_units.sql").exists()
