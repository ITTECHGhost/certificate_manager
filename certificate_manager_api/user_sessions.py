"""Login tokens: the server learns WHO calls it (2026-11-29, closes the gap noted 2026-11-20).

/api/login and /personnel/login hand out a random token; the client sends it as
`Authorization: Bearer <token>`. Only its SHA-256 is stored (table user_sessions, 0015).
A token lives TOKEN_HOURS after its last use. Before migration 0015 is run every function
here quietly does nothing, so logins keep working.
"""
import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional

from deps import logger
import activity_log

TOKEN_HOURS = 12
ENFORCE = False             # set from app_keys.json "token_enforce" by main.py
TOUCH_EVERY_SECONDS = 300   # extend the expiry at most once per 5 min (no write per request)


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def issue(conn, personnel_id: int, client_ip: Optional[str] = None) -> Optional[str]:
    token = secrets.token_urlsafe(32)
    cur = conn.cursor()
    try:
        activity_log.log_expired_sessions(conn)   # keep a trace of sessions that ran out (0016)
        cur.execute("DELETE FROM user_sessions WHERE expires_at < NOW()")
        cur.execute("INSERT INTO user_sessions (token_sha256, personnel_id, client_ip, last_used_at, expires_at) "
                    "VALUES (%s, %s, %s, NOW(), %s)",
                    (_sha(token), personnel_id, (client_ip or "")[:64],
                     datetime.now() + timedelta(hours=TOKEN_HOURS)))
        conn.commit()
        return token
    except Exception as exc:
        conn.rollback()
        logger.warning(f"Login token not issued (migration 0015 run?): {exc}")
        return None
    finally:
        cur.close()


def lookup(conn, token: str) -> Optional[dict]:
    """{"id", "role"} of an active user whose token is still valid, else None."""
    if not token:
        return None
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT s.id AS sid, s.personnel_id, s.last_used_at, p.personnel_role, p.username "
                    "FROM user_sessions s JOIN personnel p ON p.id = s.personnel_id "
                    "WHERE s.token_sha256 = %s AND s.expires_at >= NOW() AND p.is_active = 1 LIMIT 1",
                    (_sha(token),))
        row = cur.fetchone()
        if not row:
            return None
        last = row.get("last_used_at")
        if not last or (datetime.now() - last).total_seconds() > TOUCH_EVERY_SECONDS:
            cur.execute("UPDATE user_sessions SET last_used_at = NOW(), expires_at = %s WHERE id = %s",
                        (datetime.now() + timedelta(hours=TOKEN_HOURS), row["sid"]))
            conn.commit()
        return {"id": int(row["personnel_id"]), "role": str(row.get("personnel_role") or "").lower(),
                "username": row.get("username")}
    except Exception:
        conn.rollback()
        return None
    finally:
        cur.close()


def revoke(conn, token: str) -> None:
    if not token:
        return
    cur = conn.cursor()
    try:
        cur.execute("DELETE FROM user_sessions WHERE token_sha256 = %s", (_sha(token),))
        conn.commit()
    except Exception:
        conn.rollback()
    finally:
        cur.close()


def bearer(request) -> str:
    h = request.headers.get("Authorization", "")
    return h[7:].strip() if h[:7].lower() == "bearer " else ""
