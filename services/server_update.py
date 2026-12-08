# =============================================================================
# services/server_update.py — talk to /api/admin/server-update (Settings card)
# =============================================================================

import os
import time
import uuid
import logging
from typing import Any, Callable, Dict, Optional, Tuple

import api_client
from api_config import get_api_url
from sync_engine import is_online

logger = logging.getLogger("server_update")
BASE = "/api/admin/server-update"


def get_status() -> Optional[Dict[str, Any]]:
    """{'server_version', 'pending', 'last', 'updater_running'} or None when the server can't say."""
    if not is_online():
        return None
    try:
        resp = api_client.get(f"{get_api_url()}{BASE}/status", timeout=5.0)
        if resp.status_code == 200:
            return resp.json()
        logger.warning(f"Server update status: HTTP {resp.status_code}")
    except Exception as e:
        logger.warning(f"Server update status failed: {e}")
    return None


def describe_receive(receive: Optional[dict]) -> str:
    """One line on what the server got of the upload (from /status 'receive'), or ''."""
    r = receive or {}
    if not r:
        return ""
    got, total = (r.get("received") or 0) / 1048576, (r.get("total") or 0) / 1048576
    pct = f" ({got * 100 / total:.0f}%)" if total else ""
    amount = f"{got:.1f} من {total:.1f} MB{pct}"
    state = r.get("state")
    if state == "receiving":
        return f"الخادم يستلم الملف: {amount}"
    if state == "checking":
        return f"الخادم استلم الملف كاملاً — {r.get('step') or 'جاري التحقق'}"
    if state == "stored":
        return r.get("step") or "تم حفظ التحديث على الخادم"
    if state == "failed":
        return f"توقف على الخادم: {r.get('message') or 'سبب غير معروف'} (استلم {amount})"
    return ""


def diagnose(receive: Optional[dict], sent: int, total: int, error: str) -> str:
    """Plain reason for a failed upload, using what the server says it received."""
    r = receive or {}
    if not r or not r.get("started_at"):
        return ("لم يصل الطلب إلى الخادم أبداً: تأكد أن الخادم محدّث إلى 2.6.5 أو أحدث، "
                "وأن الاتصال بالشبكة يعمل.")
    got = r.get("received") or 0
    if r.get("state") == "failed":
        return f"الخادم أوقف الرفع: {r.get('message')}"
    if r.get("state") == "receiving" and got < (r.get("total") or total):
        if sent >= total:
            return (f"هذا الجهاز أرسل الملف كاملاً لكن الخادم استلم {got / 1048576:.1f} MB فقط: "
                    "شيء في الطريق (جدار حماية/برنامج حماية/الشبكة) يحجز البيانات.")
        return f"انقطع الإرسال بعد {sent / 1048576:.1f} MB: {error}"
    if r.get("state") == "checking":
        return f"الخادم استلم الملف وتوقف عند: {r.get('step')} — {error}"
    return error


def _detail(resp) -> str:
    try:
        return str(resp.json().get("detail") or resp.text[:200])
    except Exception:
        return resp.text[:200]


class MultipartStream:
    """multipart/form-data body read in 1 MB pieces, reporting progress(sent, total).

    requests' files= builds the whole body in memory (the update zip is ~300 MB) and gives
    no progress. This object has a length, so requests sends a Content-Length header
    (not chunked), and read() is called as the socket takes the data.
    """
    CHUNK = 1024 * 1024

    def __init__(self, fields: Dict[str, str], file_field: str, file_path: str,
                 content_type: str = "application/zip", progress: Optional[Callable[[int, int], None]] = None):
        self.boundary = "----CertManUpload" + uuid.uuid4().hex
        b = self.boundary
        head = b"".join(
            f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode("utf-8")
            for k, v in fields.items())
        head += (f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; '
                 f'filename="{os.path.basename(file_path)}"\r\nContent-Type: {content_type}\r\n\r\n').encode("utf-8")
        self._head, self._tail = head, f"\r\n--{b}--\r\n".encode("ascii")
        self._file = open(file_path, "rb")
        self._total = len(head) + os.path.getsize(file_path) + len(self._tail)
        self._stage, self._sent, self._progress = 0, 0, progress

    @property
    def content_type(self) -> str:
        return f"multipart/form-data; boundary={self.boundary}"

    def __len__(self) -> int:
        return self._total

    def read(self, size: int = -1) -> bytes:
        size = self.CHUNK if size is None or size < 0 else size
        data = b""
        if self._stage == 0:
            data, self._stage = self._head, 1
        elif self._stage == 1:
            data = self._file.read(size)
            if not data:
                data, self._stage = self._tail, 2
        if data:
            self._sent += len(data)
            if self._progress:
                try:
                    self._progress(self._sent, self._total)
                except Exception:
                    pass
        return data

    def close(self) -> None:
        self._file.close()


def upload(zip_path: str, username: str, password: str, run_at: str = "now",
           progress: Optional[Callable[[int, int], None]] = None) -> Tuple[bool, str, Optional[dict]]:
    """Sends the update zip. run_at: 'now' or 'YYYY-MM-DDTHH:MM'. Returns (ok, message, pending).
    progress(sent_bytes, total_bytes) is called from this (worker) thread as the data goes out."""
    name = os.path.basename(zip_path)
    if not is_online():
        logger.warning(f"Server update upload not started ({name}): the program is offline")
        return False, "تحديث الخادم يحتاج الاتصال بالخادم", None
    if not os.path.isfile(zip_path):
        logger.warning(f"Server update upload not started: {zip_path} not found")
        return False, "ملف التحديث غير موجود", None
    size_mb = os.path.getsize(zip_path) / 1048576
    logger.info(f"Server update upload started: {name} ({size_mb:.1f} MB), run_at={run_at}")
    started = time.monotonic()
    sent = {"n": 0}

    def _progress(s: int, t: int):
        sent["n"] = s
        if progress:
            progress(s, t)

    try:
        body = MultipartStream({"username": username, "password": password, "run_at": run_at},
                               "file", zip_path, progress=_progress)
        try:
            resp = api_client.post(
                f"{get_api_url()}{BASE}/upload",
                data=body,
                headers={"Content-Type": body.content_type},
                timeout=900.0,
            )
        finally:
            body.close()
        took = time.monotonic() - started
        if resp.status_code == 200:
            pending = resp.json().get("pending")
            logger.info(f"Server update upload accepted in {took:.0f}s: {pending}")
            return True, "", pending
        detail = _detail(resp)
        logger.warning(f"Server update upload refused in {took:.0f}s: HTTP {resp.status_code} {detail}")
        return False, detail, None
    except Exception as e:
        logger.error(f"Server update upload failed after {time.monotonic() - started:.0f}s, "
                     f"{sent['n'] / 1048576:.1f} of {size_mb:.1f} MB sent: {e!r}")
        return False, f"تعذر رفع التحديث: {e}", None


def repair_task(username: str, password: str) -> Tuple[bool, str]:
    """Asks the server to check, turn on and start its update task. Returns (ok, Arabic text)."""
    try:
        resp = api_client.post(f"{get_api_url()}{BASE}/repair",
                               data={"username": username, "password": password}, timeout=60.0)
    except Exception as e:
        return False, f"تعذر الاتصال بالخادم: {e}"
    if resp.status_code == 404:
        return False, "الخادم أقدم من 2.6.7: ثبّت هذا الإصدار مرة واحدة بملف Update.bat على الخادم"
    if resp.status_code != 200:
        return False, _detail(resp)
    r = resp.json()
    done = {"created": "أُنشئت المهمة", "enabled": "فُعّلت المهمة"}
    steps = "، ".join(done.get(a, a) for a in r.get("actions") or []) or "المهمة موجودة ومفعّلة"
    if r.get("ok") and r.get("started"):
        return True, f"{steps}، وبدأ تشغيلها الآن"
    return False, f"{steps} — حالة المهمة: {r.get('state')}"


def cancel(username: str, password: str) -> Tuple[bool, str]:
    if not is_online():
        return False, "يحتاج الاتصال بالخادم"
    try:
        resp = api_client.post(f"{get_api_url()}{BASE}/cancel",
                               data={"username": username, "password": password}, timeout=10.0)
        if resp.status_code == 200:
            return True, ""
        return False, _detail(resp)
    except Exception as e:
        return False, str(e)


def request_mode(mode: str, username: str, password: str) -> Tuple[bool, str]:
    """Asks the server to switch to 'https' or 'http' (applied by the updater task within a minute)."""
    if not is_online():
        return False, "يحتاج الاتصال بالخادم"
    try:
        resp = api_client.post(f"{get_api_url()}{BASE}/mode",
                               data={"mode": mode, "username": username, "password": password}, timeout=10.0)
        if resp.status_code == 200:
            return True, ""
        return False, _detail(resp)
    except Exception as e:
        return False, str(e)


STATE_AR = {"running": "قيد التنفيذ", "done": "تم بنجاح", "failed": "فشل — بقي الإصدار السابق"}


def describe(status: Optional[dict]) -> Dict[str, str]:
    """Arabic lines for the card: version, pending, last result, updater health."""
    if not status:
        return {"version": "غير متاح (الخادم غير متصل)", "pending": "", "last": "", "warning": ""}
    pending = status.get("pending") or {}
    last = status.get("last") or {}
    out = {
        "version": status.get("server_version") or "غير معروف (أقدم من 2.3.0)",
        "pending": (f"بانتظار التنفيذ: الإصدار {pending.get('version')} في {pending.get('run_at', '').replace('T', ' ')}"
                    f" — رفعه {pending.get('uploaded_by', '')}") if pending else "",
        "last": (f"آخر تحديث: {last.get('version')} — {STATE_AR.get(last.get('state'), last.get('state', ''))}"
                 f" ({(last.get('finished_at') or last.get('started_at') or '').replace('T', ' ')})") if last else "",
        "warning": "" if status.get("updater_running") else
                   "مهمة التحديث على الخادم لا تعمل: ثبّت هذا الإصدار مرة واحدة بملف Update.bat (USB).",
    }
    return out
