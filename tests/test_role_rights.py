"""Rights given through a ROLE count on the routers that have their own check (2026-12-15, DEV).

Seen: staff on the SERVER laptop had to be made admin to archive signed copies, save official
ranking lists or answer notes: those routers read only personnel_permissions (rights given to the
person), never the role (user_roles -> roles.allowed_actions / allowed_pages)."""
import json
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "certificate_manager_api"))
import permission_guard as pg  # noqa: E402
from routers import feedback as fb  # noqa: E402
from routers import issued_doc_files as idf  # noqa: E402
from routers import official_rankings as R  # noqa: E402


class _Cur:
    def __init__(self, c):
        self.c, self._rows = c, []

    def execute(self, sql, params=()):
        s = " ".join(sql.split()).upper()
        if "FROM PERSONNEL_PERMISSIONS" in s:
            self._rows = [{"permission_key": k} for k in self.c.grants]
        elif "FROM USER_ROLES" in s:
            self._rows = [{"role_id": self.c.role_id}] if self.c.role_id else []
        elif "FROM ROLES" in s:
            self._rows = [self.c.role] if self.c.role else []
        elif "FROM PERSONNEL" in s:
            self._rows = [self.c.user]
        else:
            self._rows = []

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def close(self):
        pass


class _Conn:
    def __init__(self, role_id="clerk", actions=(), pages=(), grants=()):
        self.user = {"id": 2, "personnel_role": "user", "is_active": 1}
        self.role_id, self.grants = role_id, list(grants)
        self.role = {"allowed_actions": json.dumps(list(actions)), "allowed_pages": json.dumps(list(pages))}

    def cursor(self, **k):
        return _Cur(self)


def test_archive_allowed_by_role_action():
    idf._require(_Conn(actions=["issued_certs:archive"]), 2, "issued_certs:archive")


def test_archive_refused_when_role_lacks_it():
    with pytest.raises(HTTPException) as e:
        idf._require(_Conn(actions=["students:view"]), 2, "issued_certs:archive")
    assert e.value.status_code == 403


def test_admin_only_archive_action_allowed_for_admin_role():
    idf._require(_Conn(role_id="admin"), 2, None)
    with pytest.raises(HTTPException):
        idf._require(_Conn(actions=["issued_certs:archive"]), 2, None)


def test_rankings_allowed_by_role_page_or_action():
    R._require_user(_Conn(pages=["rankings"]), 2)
    R._require_user(_Conn(actions=["rankings:create"]), 2)
    with pytest.raises(HTTPException):
        R._require_user(_Conn(pages=["students"]), 2)


def test_feedback_manage_by_role_page():
    person = {"id": 2, "personnel_role": "user"}
    assert fb._is_admin(person, _Conn(pages=["feedback_manage"])) is True
    assert fb._is_admin(person, _Conn(actions=["feedback:manage"])) is True
    assert fb._is_admin(person, _Conn(pages=["students"])) is False


def test_guard_counts_role_pages(monkeypatch):
    monkeypatch.setattr(pg, "RIGHTS_TTL", 0)
    is_admin, keys = pg._load_rights(_Conn(actions=["students:edit"], pages=["rankings"]), 2)
    assert not is_admin and {"students:edit", "page:rankings"} <= keys


class _RoleRepo:
    roles = {"cert_officer": {"allowed_pages": ["home", "students", "departments", "settings"]},
             "user": {"allowed_pages": ["home", "students"]}}

    def get_user_role_id(self, uid, user_dict=None):
        return {8: "cert_officer", 36: "admin"}.get(uid, "user")

    def get_by_id(self, rid):
        return self.roles.get(rid)


def test_user_editor_shows_the_assigned_roles_screens():
    from nicegui_screens.settings.roles import role_pages_for
    israa = {"id": 8, "personnel_role": "user"}      # assigned cert_officer in user_roles
    assert role_pages_for(_RoleRepo(), 8, israa, ["home", "x"]) == {"home", "students", "departments", "settings"}
    assert role_pages_for(_RoleRepo(), 36, {"id": 36}, ["home", "x"]) == {"home", "x"}
    assert role_pages_for(_RoleRepo(), 5, None, []) == {"home", "students", "orders", "certificate", "issued_certs"}


def test_backup_and_restore_need_a_signed_in_admin_not_a_claimed_id():
    # 2026-12-15 audit: /admin/backup and /admin/restore trusted ?personnel_id=<any admin id>
    import asyncio
    from types import SimpleNamespace
    from routers import system as sysr
    admin_db = _Conn(role_id=None)
    admin_db.user = {"id": 1, "personnel_role": "admin", "is_active": 1}
    nobody = SimpleNamespace(state=SimpleNamespace(user=None))
    clerk = SimpleNamespace(state=SimpleNamespace(user={"id": 2, "role": "user"}))
    with pytest.raises(HTTPException) as e:
        sysr.admin_backup(nobody, personnel_id=1, conn=admin_db)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):
        sysr.admin_backup(clerk, personnel_id=1, conn=_Conn())   # token says id 2, a plain user
    with pytest.raises(HTTPException) as e:
        asyncio.run(sysr.admin_restore(nobody, personnel_id=1, file=None, conn=admin_db))
    assert e.value.status_code == 403


def test_template_upload_and_delete_need_settings_templates(monkeypatch, tmp_path):
    # 2026-12-15 audit: admin_secret was accepted but never checked; anyone could replace a template
    import asyncio, io as _io
    from types import SimpleNamespace
    from fastapi import UploadFile
    from routers import templates as T
    monkeypatch.setattr(pg, "RIGHTS_TTL", 0)
    monkeypatch.setattr(T, "SERVER_TEMPLATES_DIR", tmp_path)
    clerk = SimpleNamespace(state=SimpleNamespace(user={"id": 2, "role": "user"}))
    nobody = SimpleNamespace(state=SimpleNamespace(user=None))
    up = lambda: UploadFile(filename="t.docx", file=_io.BytesIO(b"x"))
    for req, conn in ((nobody, _Conn()), (clerk, _Conn(actions=["students:edit"]))):
        with pytest.raises(HTTPException) as e:
            asyncio.run(T.upload_template(req, file=up(), admin_secret=None, conn=conn))
        assert e.value.status_code == 403
        with pytest.raises(HTTPException):
            T.delete_template(req, "t.docx", conn=conn)
    assert not (tmp_path / "t.docx").exists()
    asyncio.run(T.upload_template(clerk, file=up(), admin_secret=None, conn=_Conn(actions=["settings:templates"])))
    assert (tmp_path / "t.docx").read_bytes() == b"x"


def test_offline_sync_checks_each_action(monkeypatch):
    # 2026-12-15 audit: /sync replayed queued offline writes with no permission check at all
    from types import SimpleNamespace
    from routers import sync as S
    monkeypatch.setattr(pg, "RIGHTS_TTL", 0)
    assert S.sync_permission("students", "DELETE") == "students:delete"
    assert S.sync_permission("enrollments", "INSERT") == "students:create"
    assert S.sync_permission("issued_certificates", "INSERT") == "certificates:issue"
    clerk = SimpleNamespace(state=SimpleNamespace(user={"id": 2, "role": "user"}, perm_audit=[]))
    monkeypatch.setattr(pg, "ENFORCE", True)
    assert S.sync_refusal(_Conn(actions=["students:view"]), clerk, "students", "DELETE")
    assert S.sync_refusal(_Conn(actions=["students:delete"]), clerk, "students", "DELETE") is None
    called = []
    monkeypatch.setattr(S, "_apply_sync_actions", lambda *a, **k: called.append(1))
    act = S.SyncAction(id=1, table_name="students", operation="DELETE", temp_id=5, payload={"id": 5})
    out = S.sync_offline_queue(clerk, S.SyncPayload(actions=[act]), conn=_Conn(actions=["students:view"]))
    assert not called and out["failed"] and out["failed"][0]["queue_id"] == 1
    with pytest.raises(HTTPException) as e:
        S.process_offline_sync_batch(clerk, {"actions": [{"table_name": "students", "operation": "DELETE",
                                                          "temp_id": 5, "payload": {"id": 5}}]},
                                     conn=_Conn(actions=["students:view"]))
    assert e.value.status_code == 403
    monkeypatch.setattr(pg, "ENFORCE", False)    # audit mode: allowed, only noted
    assert S.sync_refusal(_Conn(actions=[]), clerk, "students", "DELETE") is None
    assert "students:delete" in clerk.state.perm_audit
