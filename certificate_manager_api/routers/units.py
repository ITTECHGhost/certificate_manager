"""Units (migration 0017, 2026-12-15): Student Affairs / Certificates. Plan: docs/plans/split_student_affairs.md

GET  /units                      active units
GET  /personnel/{id}/units       {"enabled", "enforce" (unit_enforce), "units": [code], "admin_units": [code]}
PUT  /personnel/{id}/units       body {"units": [code], "admin_units": [code]} — one transaction;
                                 removed memberships get deleted_at (soft delete), never DELETE.
"enabled": false = migration 0017 not run yet; the client then hides nothing.
"""
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from deps import get_db, logger

router = APIRouter()


class UnitsPayload(BaseModel):
    units: List[str] = []
    admin_units: List[str] = []


def _missing_table(exc: Exception) -> bool:
    return getattr(exc, "errno", None) == 1146 or "doesn't exist" in str(exc)


@router.get("/units")
def list_units(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT id, code, name_ar, name_en FROM units WHERE deleted_at IS NULL ORDER BY id")
        return cur.fetchall()
    except Exception as exc:
        if _missing_table(exc):
            return []
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        cur.close()


def person_units(conn, person_id: int):
    """(units, admin_units) codes of one person; None when the units tables are missing."""
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT u.code, pu.is_unit_admin FROM personnel_units pu "
                    "JOIN units u ON u.id = pu.unit_id "
                    "WHERE pu.personnel_id = %s AND pu.deleted_at IS NULL AND u.deleted_at IS NULL",
                    (person_id,))
        rows = cur.fetchall()
    except Exception as exc:
        if _missing_table(exc):
            return None
        raise
    finally:
        cur.close()
    return ([r["code"] for r in rows], [r["code"] for r in rows if r.get("is_unit_admin")])


@router.get("/personnel/{person_id}/units")
def get_person_units(person_id: int, conn=Depends(get_db)):
    try:
        got = person_units(conn, person_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    import permission_guard as pg
    if got is None:
        return {"enabled": False, "enforce": False, "units": [], "admin_units": []}
    return {"enabled": True, "enforce": pg.UNIT_ENFORCE, "units": got[0], "admin_units": got[1]}


def _may_manage(conn, user) -> bool:
    import permission_guard as pg
    if not user or not user.get("id"):
        return False
    is_admin, keys = pg.user_rights(conn, int(user["id"]))
    return is_admin or "personnel:manage" in keys


@router.put("/personnel/{person_id}/units")
def set_person_units(person_id: int, payload: UnitsPayload, request: Request, conn=Depends(get_db)):
    # Always enforced (not audit): unit membership is what opens the other unit's screens.
    if not _may_manage(conn, getattr(request.state, "user", None)):
        raise HTTPException(status_code=403, detail="لا تملك صلاحية «personnel:manage»")
    wanted = list(dict.fromkeys(c for c in payload.units if c))
    admin_of = {c for c in payload.admin_units if c in wanted}
    cur = conn.cursor(dictionary=True, buffered=True)
    try:
        cur.execute("SELECT id FROM personnel WHERE id = %s", (person_id,))
        if not cur.fetchone():
            raise HTTPException(status_code=404, detail="الموظف غير موجود")
        cur.execute("SELECT id, code FROM units WHERE deleted_at IS NULL")
        ids = {r["code"]: r["id"] for r in cur.fetchall()}
        unknown = [c for c in wanted if c not in ids]
        if unknown:
            raise HTTPException(status_code=422, detail=f"وحدة غير معروفة: {', '.join(unknown)}")
        cur.execute("SELECT pu.id, u.code, pu.is_unit_admin FROM personnel_units pu "
                    "JOIN units u ON u.id = pu.unit_id WHERE pu.personnel_id = %s AND pu.deleted_at IS NULL",
                    (person_id,))
        current = {r["code"]: r for r in cur.fetchall()}
        for code, row in current.items():
            if code not in wanted:
                cur.execute("UPDATE personnel_units SET deleted_at = NOW() WHERE id = %s", (row["id"],))
            elif bool(row["is_unit_admin"]) != (code in admin_of):
                cur.execute("UPDATE personnel_units SET is_unit_admin = %s WHERE id = %s",
                            (1 if code in admin_of else 0, row["id"]))
        for code in wanted:
            if code not in current:
                cur.execute("INSERT INTO personnel_units (personnel_id, unit_id, is_unit_admin) "
                            "VALUES (%s, %s, %s)", (person_id, ids[code], 1 if code in admin_of else 0))
        conn.commit()
    except HTTPException:
        conn.rollback()
        raise
    except Exception as exc:
        conn.rollback()
        if _missing_table(exc):
            raise HTTPException(status_code=409, detail="الوحدات غير مفعّلة بعد (migration 0017)")
        logger.error(f"set_person_units {person_id}: {exc}")
        raise HTTPException(status_code=500, detail=str(exc))
    finally:
        cur.close()
    import permission_guard as pg
    pg.forget_user(person_id)
    return {"status": "success", "units": wanted, "admin_units": sorted(admin_of)}
