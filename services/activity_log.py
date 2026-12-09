# =============================================================================
# services/activity_log.py — read the server's user activity log (Settings > سجل النشاط)
# =============================================================================

import logging
from datetime import datetime
from typing import Optional, Tuple

import api_client
from api_config import get_api_url

logger = logging.getLogger("activity_log")
URL = "/api/admin/activity"

EVENT_LABELS = {
    "login": "تسجيل دخول",
    "login_failed": "محاولة دخول فاشلة",
    "logout": "تسجيل خروج",
    "session_expired": "انتهاء الجلسة",
    "action": "عملية",
    "refused": "رُفضت (لا صلاحية)",
    "audit_refused": "ستُرفض عند تفعيل الصلاحيات",
}
COLUMNS = [("created_at", "الوقت"), ("event_label", "الحدث"), ("user_name", "المستخدم"),
           ("client_host", "الحاسبة"), ("client_ip", "IP"), ("app_version", "الإصدار"),
           ("method", "الطريقة"), ("path", "المسار"), ("detail", "التفاصيل"), ("status_code", "النتيجة")]


def fetch(*, event=None, date_from=None, date_to=None, q=None, limit=50, offset=0) -> Tuple[Optional[dict], str]:
    """({"total", "rows"}, "") or (None, reason)."""
    params = {k: v for k, v in {"event": event, "date_from": date_from, "date_to": date_to, "q": q,
                                "limit": limit, "offset": offset}.items() if v not in (None, "")}
    try:
        resp = api_client.get(f"{get_api_url()}{URL}", params=params, timeout=15.0)
    except Exception as exc:
        return None, f"تعذر الاتصال بالخادم: {exc}"
    if resp.status_code == 200:
        data = resp.json()
        for r in data.get("rows") or []:
            r["event_label"] = EVENT_LABELS.get(r.get("event"), r.get("event"))
        return data, ""
    if resp.status_code == 403:
        return None, "هذا السجل للمسؤول فقط"
    if resp.status_code == 404:
        return None, "الخادم أقدم من هذه الميزة: حدّث الخادم"
    try:
        detail = resp.json().get("detail")
    except Exception:
        detail = resp.text[:200]
    return None, f"خطأ من الخادم ({resp.status_code}): {detail}"


def build_workbook(rows: list) -> bytes:
    """The rows as an Excel sheet, right to left."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font

    wb = Workbook()
    ws = wb.active
    ws.title = "سجل النشاط"
    ws.sheet_view.rightToLeft = True
    ws.append([t for _, t in COLUMNS])
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([r.get(k) for k, _ in COLUMNS])
    for i, w in enumerate((20, 24, 20, 18, 15, 9, 8, 40, 50, 8), start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def fetch_all(max_rows: int = 20000, **filters) -> Tuple[list, str]:
    """Every row matching the filters (500 per call, at most max_rows) for the Excel export."""
    rows, offset = [], 0
    while len(rows) < max_rows:
        data, err = fetch(limit=500, offset=offset, **filters)
        if data is None:
            return rows, err
        batch = data.get("rows") or []
        rows += batch
        if len(batch) < 500:
            break
        offset += 500
    return rows, ""


def export_name() -> str:
    return f"سجل_النشاط_{datetime.now():%Y%m%d_%H%M}.xlsx"
