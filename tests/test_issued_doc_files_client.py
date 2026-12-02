"""Client side: upload() sends the handwritten certificate_number as a form field."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import services.issued_doc_files as idf  # noqa: E402


class _Resp:
    status_code = 200
    text = ""

    def json(self):
        return {"id": 1}


def _capture(monkeypatch):
    calls = []

    def fake_post(url, files=None, data=None, timeout=None):
        calls.append({"url": url, "data": dict(data or {})})
        return _Resp()

    monkeypatch.setattr(idf, "_need_online", lambda: None)
    monkeypatch.setattr(idf, "_base", lambda: "http://x/api/issued-doc-files")
    monkeypatch.setattr(idf.api_client, "post", fake_post)
    return calls


def test_certificate_number_is_sent(monkeypatch):
    calls = _capture(monkeypatch)
    idf.upload(7, "scan.pdf", b"%PDF", 3, certificate_number="420/44")
    assert calls[0]["data"]["certificate_number"] == "420/44"


def test_certificate_number_omitted_when_not_given(monkeypatch):
    calls = _capture(monkeypatch)
    idf.upload(7, "scan.pdf", b"%PDF", 3)
    assert "certificate_number" not in calls[0]["data"]
