"""Printing a certificate without a number (number is added later at archiving).

Online the payload must carry JSON null; offline the record must be queued with None.
"""
from data.repositories import certificates as mod


class _Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"new_id": 9}


def _setup(monkeypatch, online: bool):
    queued, sent = [], []
    monkeypatch.setattr(mod, "is_online", lambda: online)

    def fake_post(url, json=None, **kw):
        sent.append(json)
        return _Resp()

    monkeypatch.setattr(mod.api_client, "post", fake_post)
    monkeypatch.setattr("data.query.insert_offline_issued_certificate", lambda **kw: queued.append(kw) or -1)
    monkeypatch.setattr("sync_engine.mark_cert_number_used", lambda n: (_ for _ in ()).throw(AssertionError("no number to mark")))
    monkeypatch.setattr(mod, "log_activity", lambda *a, **k: None)
    monkeypatch.setattr(mod, "log_system", lambda *a, **k: None)
    return queued, sent


def test_offline_print_without_number_is_queued_with_none(monkeypatch):
    queued, sent = _setup(monkeypatch, online=False)
    mod.IssuedCertificateRepository().insert(student_id=1, issue_date="2026-12-02", certificate_number=None)
    assert len(queued) == 1
    assert queued[0]["certificate_number"] is None
    assert sent == []


def test_online_print_without_number_sends_null(monkeypatch):
    queued, sent = _setup(monkeypatch, online=True)
    assert mod.IssuedCertificateRepository().insert(student_id=1, issue_date="2026-12-02", certificate_number=None) == 9
    assert sent[0]["certificate_number"] is None
    assert queued == []


def test_blank_number_is_treated_as_no_number(monkeypatch):
    queued, sent = _setup(monkeypatch, online=True)
    mod.IssuedCertificateRepository().insert(student_id=1, issue_date="2026-12-02", certificate_number="   ")
    assert sent[0]["certificate_number"] is None
