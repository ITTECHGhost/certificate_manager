"""make_ids as a library: load / photo_names / thumbnail / render with SYNTHETIC data only."""
import importlib.util
import io
import os
import zipfile
from datetime import datetime

import openpyxl
import pytest
from PIL import Image

_p = os.path.join(os.path.dirname(__file__), "..", "tools", "student_ids", "make_ids.py")
_spec = importlib.util.spec_from_file_location("make_ids_lib_under_test", _p)
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)

HEADER = ["Timestamp", "الاسم بالعربي", "الاسم بالانجليزي", "تاريخ الميلاد", "القسم",
          "نوع الدراسة", "عنوان السكن", "المرحلة", "Email Address", "رقم الهاتف"]


def _photo():
    img = Image.new("RGB", (400, 600), "white")
    img.paste(Image.new("RGB", (200, 300), (120, 60, 30)), (100, 200))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture()
def env(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    t1, t2, t3 = (datetime(2026, 11, 20, 10, m) for m in (5, 20, 40))
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEADER)
    ws.append([t1, "احمد علي حسن", "Ahmed Ali Hassan", "01/02/2000", "علوم الحاسوب", "الصباحية",
               "بغداد", "الثالثة", "a@example.com", "07701111111"])
    ws.append([t2, "سارة كريم محمد", "Sara Karim Mohammed", "05/06/2001", "علوم الحاسوب", "الصباحية",
               "بغداد", "الثانية", "b@example.com", "07702222222"])
    ws.append([t3, "Bad Arabic Name", "Bad Name", "01/01/2000", "علوم الحاسوب", "الصباحية",
               "بغداد", "الاولى", "c@example.com", "07703333333"])
    xlsx = data / "form.xlsx"
    wb.save(xlsx)
    zp = data / "photos.zip"
    with zipfile.ZipFile(zp, "w") as z:
        for t, nm in ((t1, "p1 - احمد علي.jpg"), (t2, "p2 - سارة كريم.jpg")):
            zi = zipfile.ZipInfo(nm, date_time=(t.year, t.month, t.day, t.hour, t.minute - 1, 0))
            z.writestr(zi, _photo())
    front = Image.new("RGB", (1063, 650), "white")
    back = Image.new("RGB", (1063, 650), "grey")
    return data, xlsx, zp, front, back


def test_load_matches_and_flags_problems(env):
    data, xlsx, zp, _, _ = env
    rows = mk.load(str(xlsx), str(zp), str(data))
    assert len(rows) == 3
    by = {r["email"]: r for r in rows}
    assert by["a@example.com"]["photo"] == "p1 - احمد علي.jpg"
    assert by["a@example.com"]["problems"] == []
    assert by["b@example.com"]["photo"] == "p2 - سارة كريم.jpg"
    bad = by["c@example.com"]
    assert bad["photo"] is None
    assert any("حروف إنجليزية" in p for p in bad["problems"])
    assert any("لم يتم العثور" in p for p in bad["problems"])


def test_photo_names_and_thumbnail(env):
    _, _, zp, _, _ = env
    names = mk.photo_names(str(zp))
    assert len(names) == 2
    th = mk.thumbnail(str(zp), names[0], size=100)
    img = Image.open(io.BytesIO(th))
    assert img.format == "JPEG" and max(img.size) <= 100


def test_render_makes_pdf_and_skips_bad_row(env):
    data, xlsx, zp, front, back = env
    rows = mk.load(str(xlsx), str(zp), str(data))
    out = str(data / "output")
    res = mk.render(rows, "23/11/2026", "", "30/09/2027", str(data), out, front, back)
    assert res["made"] == 2 and res["failed"] == 1
    assert os.path.getsize(res["pdf"]) > 1000
    assert os.path.exists(res["report"])
    # fixing the bad row (edit + chosen photo) makes its card too
    bad = next(r for r in rows if r["email"] == "c@example.com")
    bad["name"] = "خالد يوسف"
    bad["photo_bytes"] = _photo()
    assert mk.recheck(bad) == []
    res2 = mk.render([bad], "23/11/2026", "", "30/09/2027", str(data), out, front, back)
    assert res2["made"] == 1 and res2["failed"] == 0
    # only_new: nothing changed -> nothing made
    res3 = mk.render(rows[:2], "23/11/2026", "", "30/09/2027", str(data), out, front, back, only_new=True)
    assert res3["made"] == 0 and res3["already"] == 2
