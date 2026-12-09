"""User activity log (2026-12-09, table user_activity, migration 0016).

Who signed in (or failed to), signed out, whose session expired, and every write request with
its user, PC, program version, route and result. Calls that the permission check refuses, or
would refuse once permission_enforce is on, are kept as «refused» / «audit_refused».
Rows are only added here; nothing in the program edits or deletes them.

Before 0016 is run every function quietly does nothing (one warning), so the server keeps working.
Writes use their OWN connection (record_new_conn) or a connection whose request work is already
committed (login/logout), so logging never commits half of a request.
"""
from typing import Optional

from deps import logger

EVENTS = ("login", "login_failed", "logout", "session_expired", "action", "refused", "audit_refused")
_warned = False


def _cut(v, n):
    return None if v is None else str(v)[:n]


def client_info(request) -> dict:
    """ip, PC name and program version of the caller (headers sent by api_client)."""
    if request is None:
        return {}
    h = request.headers
    return {"ip": request.client.host if request.client else None,
            "host": h.get("X-Client-Host"), "version": h.get("X-App-Version")}


def record(conn, event: str, *, personnel_id: Optional[int] = None, username: Optional[str] = None,
           ip=None, host=None, version=None, method=None, path=None, detail=None, status=None) -> bool:
    """Add one row and commit it. Never raises."""
    global _warned
    cur = None
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO user_activity (event, personnel_id, username, client_ip, client_host, app_version, "
            "method, path, detail, status_code) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (_cut(event, 24), personnel_id, _cut(username, 100), _cut(ip, 64), _cut(host, 100),
             _cut(version, 20), _cut(method, 8), _cut(path, 255), _cut(detail, 500), status))
        conn.commit()
        return True
    except Exception as exc:
        try:
            conn.rollback()
        except Exception:
            pass
        if not _warned:
            _warned = True
            logger.warning(f"Activity not logged (migration 0016 run?): {exc}")
        return False
    finally:
        if cur is not None:
            cur.close()


def record_request(conn, event: str, request, *, personnel_id=None, username=None, detail=None,
                   status=None) -> bool:
    info = client_info(request)
    return record(conn, event, personnel_id=personnel_id, username=username, ip=info.get("ip"),
                  host=info.get("host"), version=info.get("version"),
                  method=request.method if request is not None else None,
                  path=request.url.path if request is not None else None, detail=detail, status=status)


def record_new_conn(get_db, event: str, request, **kw) -> bool:
    """Same as record_request on a fresh pooled connection (used by the middleware)."""
    try:
        gen = get_db()
        conn = next(gen)
    except Exception:
        return False
    try:
        return record_request(conn, event, request, **kw)
    finally:
        gen.close()


def log_expired_sessions(conn) -> None:
    """Copy sessions that ran out into the log (called just before user_sessions deletes them)."""
    cur = None
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO user_activity (event, personnel_id, username, client_ip, detail) "
            "SELECT 'session_expired', s.personnel_id, p.username, s.client_ip, "
            "CONCAT('signed in ', s.created_at, ', last used ', IFNULL(s.last_used_at, '-')) "
            "FROM user_sessions s LEFT JOIN personnel p ON p.id = s.personnel_id WHERE s.expires_at < NOW()")
    except Exception:
        pass    # before 0016: nothing to copy into; the caller's DELETE still runs
    finally:
        if cur is not None:
            cur.close()


def search(conn, *, personnel_id=None, event=None, date_from=None, date_to=None, text=None,
           limit: int = 50, offset: int = 0) -> dict:
    """{"total", "rows"} newest first. Filters are optional; text matches user name, path or detail."""
    where, args = [], []
    if personnel_id:
        where.append("a.personnel_id = %s"); args.append(int(personnel_id))
    if event:
        where.append("a.event = %s"); args.append(event)
    if date_from:
        where.append("a.created_at >= %s"); args.append(f"{date_from} 00:00:00")
    if date_to:
        where.append("a.created_at <= %s"); args.append(f"{date_to} 23:59:59")
    if text:
        like = f"%{text}%"
        where.append("(a.username LIKE %s OR a.path LIKE %s OR a.detail LIKE %s OR a.client_host LIKE %s)")
        args += [like, like, like, like]
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    limit = max(1, min(int(limit or 50), 500))
    offset = max(0, int(offset or 0))
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute(f"SELECT COUNT(*) AS n FROM user_activity a{sql_where}", tuple(args))
        total = int((cur.fetchone() or {}).get("n") or 0)
        cur.execute(
            "SELECT a.id, a.created_at, a.event, a.personnel_id, COALESCE(p.name_ar, a.username) AS user_name, "
            "a.username, a.client_ip, a.client_host, a.app_version, a.method, a.path, a.detail, a.status_code "
            f"FROM user_activity a LEFT JOIN personnel p ON p.id = a.personnel_id{sql_where} "
            "ORDER BY a.id DESC LIMIT %s OFFSET %s", tuple(args) + (limit, offset))
        rows = cur.fetchall()
        for r in rows:
            if r.get("created_at") is not None:
                r["created_at"] = str(r["created_at"])
        return {"total": total, "rows": rows}
    finally:
        cur.close()
