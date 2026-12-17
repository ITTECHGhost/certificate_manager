"""Server check of action rights (view/add/edit/delete) for every write request (2026-12-03).

Each write (POST/PUT/PATCH/DELETE route, or a write stored procedure through /sp/write) maps to
one permission key of the client's catalog (data/repositories/personnel.py ALL_SYSTEM_PERMISSIONS).
A user may do it when: admin, or the key is in their personnel_permissions grants or in the
allowed_actions of their role (user_roles -> roles).

app_keys.json "permission_enforce": false (default) only LOGS «[perm audit]» lines for calls that
would be refused, so nobody loses access before the roles are set; true returns 403.
Calls without a known user (no login token yet) are left to the token guard.

Reads (2026-12-09): GET of a page's own data (students, orders, staff, rankings, issued documents,
reports) maps to its «:view» key. Shared look-ups (departments, courses, study systems) are not
checked, every page needs them. Reads are only logged (activity log «audit_refused») unless
app_keys.json "permission_enforce_reads": true; that is a separate switch on purpose.
"""
import time
import json
import logging
import re
from typing import Optional

logger = logging.getLogger("certificate_api")

ENFORCE = False   # set from app_keys.json "permission_enforce" by main.py
READ_ENFORCE = False   # set from app_keys.json "permission_enforce_reads" by main.py
RIGHTS_TTL = 60        # seconds a user's rights are cached (a changed role applies within a minute)
UNIT_ENFORCE = False   # set from app_keys.json "unit_enforce" by main.py (0017, 2026-12-15)

# Units (docs/plans/split_student_affairs.md): a key whose area is listed here also needs the
# person to belong to that unit (personnel_units). Areas not listed are shared: role keys only.
# Keep in step with the client's nicegui_ui/units.py SCREEN_UNIT (tests/test_units.py checks).
AREA_UNIT = {
    "orders": "certificates", "certificates": "certificates", "issued_certs": "certificates",
    "reports": "student_affairs", "student_ids": "student_affairs",
}


def unit_for_key(key: Optional[str]) -> Optional[str]:
    """Unit that owns a permission key («orders:edit» -> certificates), or None (shared)."""
    return AREA_UNIT.get(str(key or "").split(":", 1)[0])

# (path regex, permission key for create/edit/delete) — first match wins.
_ROUTES = [
    (r"^/api/official-rankings", "rankings"),
    (r"^/api/issued-doc-files", "issued_certs"),
    (r"^/(api/)?issued-certificates|^/certificate-numbers", "issued_certs"),
    (r"^/certificates", "certificates"),
    (r"^/(api/)?students|^/(api/)?enrollments|^/api/periods|^/academic-periods|^/thesis|^/supervisors|^/bulk-import",
     "students"),
    (r"^/(graduation-orders|orders)", "orders"),
    (r"^/departments", "departments"),
    (r"^/(api/)?courses|^/study-routines|^/api/study-routine", "courses"),
    (r"^/personnel|^/user-roles|^/roles|^/permissions", "personnel"),
    (r"^/study-systems", "settings:study_systems"),
    (r"^/settings", "settings:institution"),
]
# Never checked here: sign-in, own appearance, feedback (own checks), sync replay, reads, admin tools.
_SKIP = re.compile(r"^/(api/)?(login|logout)|^/api/user/appearance|^/api/feedback|^/sync|^/api/sync"
                   r"|^/sp/|^/ping|^/health|^/replica|^/api/admin|^/personnel/[^/]+/password")

_VERB = {"POST": "create", "PUT": "edit", "PATCH": "edit", "DELETE": "delete"}
# areas whose catalog has a single key instead of create/edit/delete
_FIXED = {"certificates": "certificates:issue", "personnel": "personnel:manage"}


def _key(area: str, verb: str) -> str:
    if ":" in area:
        return area
    if area in _FIXED:
        return _FIXED[area]
    if area == "issued_certs":
        return "issued_certs:delete" if verb == "delete" else "issued_certs:archive"
    return f"{area}:{verb}"


def required_for_route(method: str, path: str) -> Optional[str]:
    """Permission a write request needs, or None (reads and unchecked paths)."""
    verb = _VERB.get(method.upper())
    if not verb or _SKIP.search(path):
        return None
    for pattern, area in _ROUTES:
        if re.search(pattern, path):
            return _key(area, verb)
    return None


_SP_AREAS = [("GraduationOrder", "orders"), ("Department", "departments"),
             ("StudySystem", "settings:study_systems"), ("StudyRoutine", "courses"),
             ("Student", "students"), ("Thesis", "students"), ("Enrollment", "students"),
             ("AcademicPeriod", "students")]


# (path regex, view key) for reads — first match wins; look-ups and own-account paths are absent.
_READ_ROUTES = [
    (r"^/api/official-rankings", "rankings:view"),
    (r"^/api/issued-doc-files|^/(api/)?issued-certificates", "issued_certs:view"),
    (r"^/(api/)?students|^/(api/)?enrollments|^/thesis|^/supervisors", "students:view"),
    (r"^/(graduation-orders|orders)", "orders:view"),
    (r"^/personnel$|^/personnel/\d+$|^/user-roles|^/roles|^/permissions", "personnel:view"),
    (r"^/(api/)?reports", "reports:view"),
]


def required_for_read(method: str, path: str) -> Optional[str]:
    """View key a GET of a page's data needs, or None."""
    if method.upper() != "GET" or _SKIP.search(path):
        return None
    for pattern, key in _READ_ROUTES:
        if re.search(pattern, path):
            return key
    return None


def required_for_sp(proc: str) -> Optional[str]:
    """Permission a write stored procedure needs (InsertX/UpdateX/DeleteX), or None."""
    m = re.match(r"^(Insert|Update|Delete|Upsert|Save)(.+)$", proc or "")
    if not m:
        return None
    verb = {"Insert": "create", "Update": "edit", "Upsert": "edit", "Save": "edit", "Delete": "delete"}[m.group(1)]
    for part, area in _SP_AREAS:
        if part in m.group(2):
            return _key(area, verb)
    return None


_rights_cache: dict = {}


def user_rights(conn, user_id: int) -> tuple[bool, set]:
    """(is_admin, granted keys), cached RIGHTS_TTL seconds (reads are checked on every GET)."""
    hit = _rights_cache.get(user_id)
    if hit and time.monotonic() - hit[0] < RIGHTS_TTL:
        return hit[1]
    result = _load_rights(conn, user_id)
    _rights_cache[user_id] = (time.monotonic(), result)
    return result


def _load_rights(conn, user_id: int) -> tuple[bool, set]:
    """(is_admin, granted keys) of one user: personnel_permissions + the role's allowed_actions."""
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT personnel_role FROM personnel WHERE id = %s", (user_id,))
        p = cur.fetchone() or {}
        if str(p.get("personnel_role") or "").lower() == "admin":
            return True, set()
        cur.execute("SELECT permission_key FROM personnel_permissions WHERE personnel_id = %s "
                    "AND is_granted = 1", (user_id,))
        keys = {r["permission_key"] for r in cur.fetchall()}
        is_admin, role_keys = _role_rights(cur, user_id, p.get("personnel_role"))
        return is_admin, keys | role_keys
    finally:
        cur.close()


def _json_list(raw) -> list:
    if not raw:
        return []
    try:
        val = json.loads(raw.decode() if isinstance(raw, (bytes, bytearray)) else raw)
        return list(val) if isinstance(val, (list, tuple)) else []
    except Exception:
        return []


def _role_rights(cur, user_id: int, personnel_role=None) -> tuple[bool, set]:
    """(is_admin, keys) the user's ROLE gives: its allowed_actions plus «page:<x>» for each of its
    allowed_pages (the role editor's screen boxes), so a right given through the role counts the
    same as one given to the person. Role = user_roles row, else personnel_role."""
    try:
        cur.execute("SELECT role_id FROM user_roles WHERE personnel_id = %s", (user_id,))
        r = cur.fetchone()
        role_id = (r or {}).get("role_id") or personnel_role
        if str(role_id or "").lower() == "admin":
            return True, set()
        if not role_id:
            return False, set()
        cur.execute("SELECT allowed_actions, allowed_pages FROM roles WHERE id = %s", (role_id,))
        row = cur.fetchone() or {}
        return False, (set(_json_list(row.get("allowed_actions")))
                       | {f"page:{p}" for p in _json_list(row.get("allowed_pages"))})
    except Exception:   # roles tables missing on an old DB: grants only
        return False, set()


def role_allows(conn, user_id: int, personnel_role, key: Optional[str]) -> bool:
    """For routers with their own check (rankings, documents archive, notes): True when the user's
    ROLE is admin, or gives `key` (None = admin only). Call it only after the person's own grants
    said no (2026-12-15: those routers ignored the role, so staff needed admin)."""
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        is_admin, keys = _role_rights(cur, int(user_id), personnel_role)
    finally:
        cur.close()
    return is_admin or (key is not None and key in keys)


_units_cache: dict = {}


def forget_user(user_id: int) -> None:
    """Drop one user's cached rights and units (after their units or grants were saved)."""
    _rights_cache.pop(int(user_id), None)
    _units_cache.pop(int(user_id), None)


def user_units(conn, user_id: int) -> Optional[set]:
    """Unit codes of one user, cached RIGHTS_TTL seconds; None when 0017 has not run (no check)."""
    hit = _units_cache.get(user_id)
    if hit and time.monotonic() - hit[0] < RIGHTS_TTL:
        return hit[1]
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT u.code FROM personnel_units pu JOIN units u ON u.id = pu.unit_id "
                    "WHERE pu.personnel_id = %s AND pu.deleted_at IS NULL AND u.deleted_at IS NULL",
                    (user_id,))
        result = {r.get("code") for r in cur.fetchall() if r.get("code")}
    except Exception as exc:
        if getattr(exc, "errno", None) != 1146 and "doesn't exist" not in str(exc):
            logger.warning(f"[unit] units of user {user_id} not read: {exc}")
        result = None
    finally:
        cur.close()
    _units_cache[user_id] = (time.monotonic(), result)
    return result


def _unit_refusal(conn, user: dict, key: str, what: str, would_refuse, enforce) -> Optional[str]:
    """The person has the key; a unit-only key also needs their unit. Audit unless UNIT_ENFORCE
    (reads: and permission_enforce_reads, passed in as enforce=False while it is off)."""
    unit = unit_for_key(key)
    if not unit:
        return None
    units = user_units(conn, int(user["id"]))
    if units is None or unit in units:
        return None
    msg = f"هذه الشاشة لوحدة أخرى («{unit}»)"
    if UNIT_ENFORCE and enforce is not False:
        return msg
    if would_refuse is not None:
        would_refuse.append(f"unit:{unit}")
    mark = (user["id"], f"unit:{unit}")
    if mark not in _seen:
        _seen.add(mark)
        logger.warning(f"[unit audit] user {user['id']} {what} outside unit '{unit}' "
                       f"(allowed; would be refused when unit_enforce=true)")
    return None


_seen: set = set()


def check(conn, user: Optional[dict], key: Optional[str], what: str,
          would_refuse: Optional[list] = None, enforce: Optional[bool] = None) -> Optional[str]:
    """None when allowed (or nothing to check); else the refusal text. In audit mode the key is
    appended to would_refuse (the activity log keeps it) and logged once per user and key."""
    if not key or not user or not user.get("id"):
        return None
    is_admin, keys = user_rights(conn, int(user["id"]))
    if is_admin:
        return None
    if key in keys:
        return _unit_refusal(conn, user, key, what, would_refuse, enforce)
    msg = f"لا تملك صلاحية «{key}»"
    if ENFORCE if enforce is None else enforce:
        return msg
    if would_refuse is not None:
        would_refuse.append(key)
    mark = (user["id"], key)
    if mark not in _seen:
        _seen.add(mark)
        logger.warning(f"[perm audit] user {user['id']} {what} without '{key}' "
                       f"(allowed; would be refused when permission_enforce=true)")
    return None
