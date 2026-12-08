"""The server repairs and starts its own update task (fake schtasks, nothing real is run)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "certificate_manager_api"))
import updater_task as ut  # noqa: E402


class _Fake:
    def __init__(self, state):
        self.state, self.calls = state, []

    def __call__(self, args):
        self.calls.append(args[1])
        op = args[1]
        if op == "/Query":
            if self.state == "missing":
                return 1, "ERROR: The system cannot find the file specified."
            return 0, f"Status: {'Disabled' if self.state == 'disabled' else 'Ready'}"
        if op == "/Create":
            self.state = "ready"
        if op == "/Change":
            self.state = "ready"
        return 0, "SUCCESS"


def test_missing_task_is_created_and_started(monkeypatch):
    fake = _Fake("missing")
    monkeypatch.setattr(ut, "_run", fake)
    res = ut.repair_and_run()
    assert res["ok"] and res["started"] and res["actions"] == ["created"]
    assert "/Create" in fake.calls and fake.calls[-1] == "/Run"


def test_disabled_task_is_enabled(monkeypatch):
    fake = _Fake("disabled")
    monkeypatch.setattr(ut, "_run", fake)
    res = ut.repair_and_run()
    assert res["actions"] == ["enabled"] and res["started"]


def test_ready_task_only_started(monkeypatch):
    fake = _Fake("ready")
    monkeypatch.setattr(ut, "_run", fake)
    res = ut.repair_and_run()
    assert res["actions"] == [] and res["started"]
    assert "/Create" not in fake.calls and "/Change" not in fake.calls
