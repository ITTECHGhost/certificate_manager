"""Server-update upload: the server counts what it receives, the client says where it stopped."""
import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "certificate_manager_api"))
import upload_watch as uw  # noqa: E402
import services.server_update as su  # noqa: E402


def _run(app, path, chunks, total):
    msgs = [{"type": "http.request", "body": c, "more_body": i < len(chunks) - 1} for i, c in enumerate(chunks)]

    async def receive():
        return msgs.pop(0)

    async def send(_m):
        pass
    scope = {"type": "http", "path": path, "method": "POST", "client": ("10.0.0.5", 1),
             "headers": [(b"content-length", str(total).encode())]}
    asyncio.run(uw.UploadWatch(app)(scope, receive, send))


def test_counts_received_bytes():
    async def app(scope, receive, send):
        while (await receive()).get("more_body"):
            pass
    _run(app, uw.UPLOAD_PATH, [b"a" * 10, b"b" * 10, b"c" * 5], 25)
    s = uw.snapshot()
    assert s["received"] == 25 and s["total"] == 25 and s["client"] == "10.0.0.5"
    assert "الخادم استلم" in su.describe_receive({**s, "state": "checking"})


def test_other_paths_untouched():
    uw.STATE.clear()

    async def app(scope, receive, send):
        await receive()
    _run(app, "/students", [b"x"], 1)
    assert uw.snapshot() == {}


def test_diagnose():
    assert "لم يصل" in su.diagnose({}, 0, 100, "timeout")
    stuck = {"started_at": "x", "state": "receiving", "received": 10, "total": 100}
    assert "يحجز" in su.diagnose(stuck, 100, 100, "timeout")
    assert "أوقف" in su.diagnose({"started_at": "x", "state": "failed", "message": "m"}, 100, 100, "e")
