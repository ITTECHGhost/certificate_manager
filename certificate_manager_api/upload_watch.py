"""Live state of the server-update upload (2026-12-03).

An update upload (~300 MB) used to hang with no sign of where it stopped (SERVER laptop,
2.6.2 -> 2.6.3 and 2.6.3 -> 2.6.4: the client waited 900 s, nothing was stored).
UploadWatch is a plain ASGI middleware: it counts the body bytes of the upload request as
they ARRIVE (before FastAPI parses the form), logs every 10 %, and keeps STATE, which
GET /api/admin/server-update/status returns. The upload handler adds its own steps
(checking, saving, stored / failed), so the client can say where it stopped.
"""
import logging
import threading
import time
from datetime import datetime

logger = logging.getLogger("server_update")

UPLOAD_PATH = "/api/admin/server-update/upload"
STATE: dict = {}
_lock = threading.Lock()


def set_state(**kw) -> None:
    with _lock:
        STATE.update(kw, updated_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))


def snapshot() -> dict:
    with _lock:
        return dict(STATE)


class UploadWatch:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http" or scope.get("path") != UPLOAD_PATH or scope.get("method") != "POST":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers") or []}
        total = int(headers.get("content-length") or 0)
        client = (scope.get("client") or ("?",))[0]
        with _lock:
            STATE.clear()
        set_state(state="receiving", step="استلام الملف", received=0, total=total, client=client,
                  started_at=datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), message="")
        logger.info(f"Server update upload: receiving {total / 1048576:.1f} MB from {client}")
        got = {"n": 0, "next": 10, "t": time.monotonic()}

        async def counted_receive():
            msg = await receive()
            if msg.get("type") == "http.request":
                got["n"] += len(msg.get("body") or b"")
                now = time.monotonic()
                if now - got["t"] >= 1 or not msg.get("more_body"):
                    got["t"] = now
                    set_state(received=got["n"])
                if total and got["n"] * 100 >= got["next"] * total:
                    logger.info(f"Server update upload: {got['n'] * 100 // total}% received "
                                f"({got['n'] / 1048576:.1f} of {total / 1048576:.1f} MB)")
                    got["next"] = (got["n"] * 100 // total) // 10 * 10 + 10
                if not msg.get("more_body"):
                    set_state(received=got["n"], step="تم استلام الملف كاملاً؛ جاري التحقق")
            elif msg.get("type") == "http.disconnect" and snapshot().get("state") == "receiving":
                set_state(state="failed", message=f"انقطع الاتصال بعد استلام {got['n'] / 1048576:.1f} MB")
                logger.warning(f"Server update upload: client disconnected after {got['n'] / 1048576:.1f} MB")
            return msg

        try:
            await self.app(scope, counted_receive, send)
        except Exception as exc:
            set_state(state="failed", message=f"خطأ في الخادم: {exc}")
            logger.exception("Server update upload crashed")
            raise
