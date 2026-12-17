"""Units on the client (0017, 2026-12-15): which sidebar screens belong to one unit only.
Plan: docs/plans/split_student_affairs.md. The server decides (permission_guard.AREA_UNIT);
this only hides screens. Screens not listed are shared by both units.
"""
from typing import Optional

SCREEN_UNIT = {
    "orders": "certificates", "certificate": "certificates", "issued_certs": "certificates",
    "reports": "student_affairs", "student_ids": "student_affairs",
}

UNIT_NAMES = {"student_affairs": "شؤون الطلبة", "certificates": "وحدة الوثائق"}


def fetch_person_units(person_id: int) -> Optional[dict]:
    """{"enabled", "enforce", "units", "admin_units"} from the server; None when offline/old server."""
    try:
        import api_client
        from api_config import get_api_url
        resp = api_client.get(f"{get_api_url()}/personnel/{int(person_id)}/units", timeout=5.0)
        if resp.status_code == 200 and isinstance(resp.json(), dict):
            return resp.json()
    except Exception:
        pass
    return None


def save_person_units(person_id: int, units: list) -> None:
    """One PUT (one transaction on the server). Raises with the server's message on refusal."""
    import api_client
    from api_config import get_api_url
    resp = api_client.put(f"{get_api_url()}/personnel/{int(person_id)}/units",
                          json={"units": list(units), "admin_units": []}, timeout=10.0)
    if resp.status_code != 200:
        try:
            detail = resp.json().get("detail")
        except Exception:
            detail = resp.text
        raise RuntimeError(detail or f"HTTP {resp.status_code}")


def hidden_screens(info: Optional[dict]) -> set:
    """Screens of the units this person is NOT in. Nothing is hidden while units are off
    (no 0017, offline) or while the person has no unit yet and the server does not enforce."""
    if not info or not info.get("enabled"):
        return set()
    mine = set(info.get("units") or [])
    if not mine and not info.get("enforce"):
        return set()
    return {screen for screen, unit in SCREEN_UNIT.items() if unit not in mine}
