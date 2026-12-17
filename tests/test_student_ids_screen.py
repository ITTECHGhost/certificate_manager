"""Pure helpers of the «هويات الطلبة» page (synthetic data only)."""
import importlib.util
import os

import pytest

from nicegui_screens import student_ids_screen as scr


def _rows(n, bad=()):
    out = []
    for i in range(n):
        out.append({
            "key": f"s{i}@example.com",
            "name": f"طالب رقم {i}",
            "name_en": f"Student {i}",
            "email": f"s{i}@example.com",
            "problems": ["صورة غير واضحة"] if i in bad else [],
        })
    return out


def test_arabic_counts_ok_and_bad():
    rows = _rows(7, bad=(1, 4))
    assert scr.problem_counts(rows) == {"ok": 5, "bad": 2, "total": 7}
    assert scr.problem_counts([]) == {"ok": 0, "bad": 0, "total": 0}


def test_arabic_filter_problems_only_keeps_order():
    rows = _rows(6, bad=(0, 3, 5))
    assert [r["key"] for r in scr.filter_rows(rows, True)] == ["s0@example.com", "s3@example.com", "s5@example.com"]
    assert len(scr.filter_rows(rows, False)) == 6


def test_arabic_page_count_and_slice():
    assert scr.page_count(0) == 1
    assert scr.page_count(25) == 1
    assert scr.page_count(26) == 2
    rows = _rows(60)
    shown, page = scr.page_slice(rows, 1)
    assert page == 1 and len(shown) == 25 and shown[0]["key"] == "s25@example.com"
    shown, page = scr.page_slice(rows, 9)  # past the end -> last page
    assert page == 2 and len(shown) == 10
    shown, page = scr.page_slice(rows, -3)  # before the start -> first page
    assert page == 0 and len(shown) == 25


def test_arabic_thumb_src_is_jpeg_data_url_and_none_without_photo():
    assert scr._thumb_src({"photo": None, "zip": None}) is None
    assert scr._thumb_src({"photo": "missing.jpg", "zip": "no-such.zip"}) is None
    src = scr._thumb_src({"photo_bytes": _tiny_jpeg()})
    assert src.startswith("data:image/jpeg;base64,")


def _tiny_jpeg() -> bytes:
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (40, 50), (200, 30, 30)).save(buf, "JPEG")
    return buf.getvalue()


def test_arabic_photo_search_by_file_name():
    names = ["p1 - احمد علي.jpg", "p2 - سارة كريم.jpg", "P3 - Ahmed.PNG"]
    assert scr.filter_photo_names(names, "احمد") == ["p1 - احمد علي.jpg"]
    assert scr.filter_photo_names(names, "ahmed") == ["P3 - Ahmed.PNG"]
    assert scr.filter_photo_names(names, "") == names
    assert len(scr.filter_photo_names(names * 20, "", limit=40)) == 40


def test_arabic_photo_choice_replaces_other_sources():
    row = {"photo": "old.jpg", "photo_bytes": b"x", "manual_photo": "C:/m/a.jpg"}
    scr.set_photo_choice(row, "new.jpg")
    assert row["photo"] == "new.jpg" and row["photo_bytes"] is None and row["manual_photo"] is None
    scr.set_photo_choice(row, None, b"uploaded")
    assert row["photo"] is None and row["photo_bytes"] == b"uploaded"


def test_arabic_generate_error_reasons():
    rows = _rows(2)
    ok = dict(front="f.png", back="b.png", issue="23/11/2026", issue1="", expiry="30/09/2027")
    assert scr.generate_error(rows, **ok) is None
    assert scr.generate_error([], **ok) == "اقرأ الملفات أولًا"
    assert "الوجه الأمامي" in scr.generate_error(rows, **{**ok, "front": None})
    assert "يوم/شهر/سنة" in scr.generate_error(rows, **{**ok, "expiry": "2027-09-30"})
    assert "المرحلة الأولى" in scr.generate_error(rows, **{**ok, "issue1": "1/2"})


def test_photo_picker_shows_few_photos_until_search():
    # 400 phone photos from a 258 MB zip made the page reload (2026-12-14): show few until the user searches
    names = [f"p{i} - طالب.jpg" for i in range(300)]
    assert len(scr.filter_photo_names(names, "")) <= 40


def test_sheet_and_zip_remembered_after_restart(tmp_path, monkeypatch):
    # 2026-12-14: after a restart staff had to pick the form sheet and the 258 MB zip again
    xlsx, zp = tmp_path / "form.xlsx", tmp_path / "photos.zip"
    xlsx.write_bytes(b"x")
    zp.write_bytes(b"z")
    monkeypatch.setitem(scr.STATE, "data_dir", str(tmp_path))
    monkeypatch.setitem(scr.STATE, "xlsx", str(xlsx))
    monkeypatch.setitem(scr.STATE, "zip", str(zp))
    scr._remember()
    monkeypatch.setitem(scr.STATE, "xlsx", None)
    monkeypatch.setitem(scr.STATE, "zip", None)
    scr._restore_settings()
    assert scr.STATE["xlsx"] == str(xlsx) and scr.STATE["zip"] == str(zp)
    # a file deleted since is not restored
    zp.unlink()
    monkeypatch.setitem(scr.STATE, "zip", None)
    scr._restore_settings()
    assert scr.STATE["zip"] is None


def test_search_ignores_tatweel_and_vowel_marks():
    # 2026-12-17: a Google account name «ايـَة سـَمير» was not found by «اية» or «سمير»
    names = ["X1 - ايـَة سـَمير.png", "X2 - هدى علي.jpg", "IMG_2024 - زيد.jpg"]
    assert scr.filter_photo_names(names, "اية") == ["X1 - ايـَة سـَمير.png"]
    assert scr.filter_photo_names(names, "اية سمير") == ["X1 - ايـَة سـَمير.png"]
    assert scr.filter_photo_names(names, "آيه") == ["X1 - ايـَة سـَمير.png"]
    assert scr.filter_photo_names(names, "2024") == ["IMG_2024 - زيد.jpg"]
