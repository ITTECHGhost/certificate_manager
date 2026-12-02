"""A1: the hand-written number is typed at archiving (signed copy of a record without a number)."""
import asyncio
import io
import sys
from pathlib import Path

import pytest
from fastapi import HTTPException, UploadFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT / "certificate_manager_api"))

import routers.issued_doc_files as idf  # noqa: E402

PDF = b"%PDF-1.4 signed scan"
ADMIN = {"id": 1, "personnel_role": "admin", "is_active": 1}
NO_NUM = {"id": 3, "y": 2026, "certificate_number": None}


class _Cur:
    def __init__(self, conn):
        self.conn, self.lastrowid, self.rowcount = conn, 42, 1

    def execute(self, sql, params=None):
        self.conn.sql.append((sql, params))
        if self.conn.fail_insert and sql.lstrip().startswith("INSERT"):
            raise RuntimeError("boom")

    def fetchone(self):
        return self.conn.one.pop(0) if self.conn.one else None

    def fetchall(self):
        return []

    def close(self):
        pass


class _Conn:
    def __init__(self, one, fail_insert=False):
        self.one, self.fail_insert = list(one), fail_insert
        self.sql, self.commits, self.rollbacks = [], 0, 0

    def cursor(self, **k):
        return _Cur(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


@pytest.fixture(autouse=True)
def archive_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(idf, "ARCHIVE_DIR", tmp_path)
    return tmp_path


def _add(conn, number=None):
    up = UploadFile(file=io.BytesIO(PDF), filename="scan.pdf")
    return asyncio.run(idf.add_file(3, up, "signed", 1, None, conn, number))


def _writes(conn):
    return [(s, p) for s, p in conn.sql if s.lstrip().startswith(("INSERT", "UPDATE"))]


def _files(d):
    return [p for p in d.rglob("*") if p.is_file()]


@pytest.mark.parametrize("number", [None, "", "   "])
def test_missing_number_400(archive_dir, number):
    conn = _Conn([ADMIN, NO_NUM])
    with pytest.raises(HTTPException) as e:
        _add(conn, number)
    assert e.value.status_code == 400 and not _writes(conn) and not _files(archive_dir)


def test_duplicate_number_409(archive_dir):
    conn = _Conn([ADMIN, NO_NUM, {"id": 9}])
    with pytest.raises(HTTPException) as e:
        _add(conn, "420/44")
    assert e.value.status_code == 409 and not _writes(conn) and not _files(archive_dir)


def test_success_sets_trimmed_number(archive_dir):
    conn = _Conn([ADMIN, NO_NUM, None, None, None])
    out = _add(conn, "  420 / 44 ")
    assert out["archived"] is True and conn.commits == 1
    assert ("UPDATE issued_certificates SET certificate_number = %s WHERE id = %s", ("420/44", 3)) in _writes(conn)
    assert len(_files(archive_dir)) == 1


def test_failure_leaves_no_number_and_no_file(archive_dir):
    conn = _Conn([ADMIN, NO_NUM, None, None, None], fail_insert=True)
    with pytest.raises(HTTPException) as e:
        _add(conn, "420/44")
    assert e.value.status_code == 500 and conn.rollbacks == 1 and conn.commits == 0
    assert not any("certificate_number = %s" in s for s, _ in _writes(conn))
    assert not _files(archive_dir)


def test_record_with_number_ignores_field(archive_dir):
    conn = _Conn([ADMIN, {"id": 3, "y": 2026, "certificate_number": "125/26"}, None, None])
    _add(conn, "999/26")
    assert not any("certificate_number = %s" in s for s, _ in _writes(conn))
