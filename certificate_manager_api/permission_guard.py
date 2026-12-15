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
        role_id = None
        try:
            cur.execute("SELECT role_id FROM user_roles WHERE personnel_id = %s", (user_id,))
            r = cur.fetchone()
            role_id = (r or {}).get("role_id") or p.get("personnel_role")
            if role_id == "admin":
                return True, keys
            cur.execute("SELECT allowed_actions FROM roles WHERE id = %s", (role_id,))
            row = cur.fetchone()
            if row and row.get("allowed_actions"):
                raw = row["allowed_actions"]
                keys |= set(json.loads(raw.decode() if isinstance(raw, (bytes, bytearray)) else raw))
        except Exception:   # roles tables missing on an old DB: grants only
            pass
        return False, keys
    finally:
        cur.close()


_seen: set = set()


def check(conn, user: Optional[dict], key: Optional[str], what: str,
          would_refuse: Optional[list] = None, enforce: Optional[bool] = None) -> Optional[str]:
    """None when allowed (or nothing to check); else the refusal text. In audit mode the key is
    appended to would_refuse (the activity log keeps it) and logged once per user and key."""
    if not key or not user or not user.get("id"):
        return None
    is_admin, keys = user_rights(conn, int(user["id"]))
    if is_admin or key in keys:
        return None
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
