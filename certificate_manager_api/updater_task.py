"""The server repairs and starts its own update task (2026-12-08).

Updates uploaded from Settings are installed by the scheduled task «CertificateManagerServerUpdater»
(server_updater.ps1 every minute, as SYSTEM). On the SERVER laptop that task stopped running
(2.6.6 uploaded and waiting, «مهمة التحديث على الخادم لا تعمل»), and fixing it meant commands
on the server itself. The API service runs as SYSTEM, so it can check the task, create it or
turn it on, and start it at once — at server start, after an upload set to «now», and from the
Settings card's repair button.
"""
import logging
import subprocess
from pathlib import Path

logger = logging.getLogger("server_update")

TASK = "CertificateManagerServerUpdater"
API_DIR = Path(__file__).resolve().parent
_NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def _run(args: list) -> tuple[int, str]:
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=30, creationflags=_NO_WINDOW)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as exc:   # schtasks missing (not Windows) or timed out
        return 1, str(exc)


def task_state() -> str:
    """'missing', 'disabled', 'ready', 'running' or 'unknown'."""
    code, out = _run(["schtasks", "/Query", "/TN", TASK, "/FO", "LIST"])
    if code != 0:
        return "missing"
    low = out.lower()
    if "disabled" in low:
        return "disabled"
    if "running" in low:
        return "running"
    if "ready" in low:
        return "ready"
    return "unknown"


def ensure_task() -> dict:
    """Create the task if missing, turn it on if disabled. Returns {'state', 'actions', 'ok'}."""
    actions = []
    state = task_state()
    if state == "missing":
        updater = API_DIR / "server_updater.ps1"
        action = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "{updater}"'
        code, out = _run(["schtasks", "/Create", "/TN", TASK, "/SC", "MINUTE", "/MO", "1",
                          "/RU", "SYSTEM", "/RL", "HIGHEST", "/F", "/TR", action])
        actions.append("created" if code == 0 else f"create failed: {out.strip()[:200]}")
    elif state == "disabled":
        code, out = _run(["schtasks", "/Change", "/TN", TASK, "/ENABLE"])
        actions.append("enabled" if code == 0 else f"enable failed: {out.strip()[:200]}")
    state = task_state()
    ok = state in ("ready", "running")
    if actions:
        logger.info(f"Server update task: {', '.join(actions)} -> {state}")
    return {"state": state, "actions": actions, "ok": ok}


def run_now() -> bool:
    """Start the task now (it installs a due update at once instead of within the minute)."""
    code, out = _run(["schtasks", "/Run", "/TN", TASK])
    if code != 0:
        logger.warning(f"Server update task could not be started: {out.strip()[:200]}")
    return code == 0


def repair_and_run() -> dict:
    res = ensure_task()
    res["started"] = run_now() if res["ok"] else False
    return res
