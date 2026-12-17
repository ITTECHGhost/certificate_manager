# =============================================================================
# nicegui_screens/student_ids_screen.py — «هويات الطلبة»
# Student-affairs staff turn the Google-Form xlsx + photos zip into ID cards on this laptop.
# Data is real student data: it lives in the app data folder (never in the repo, never on the server).
# Logic lives in tools/student_ids/make_ids.py (library functions: load, render, photo_names, thumbnail).
# =============================================================================

import base64
import importlib.util
import json
import os
import re
from pathlib import Path

from nicegui import run, ui

from app_paths import data_path
from nicegui_ui.ui_components import UI
from nicegui_ui.upload_utils import read_upload, clear_when_done
from utils.file_delivery import deliver_file

_MAKE_IDS_PATH = Path(__file__).resolve().parent.parent / "tools" / "student_ids" / "make_ids.py"
_mk = None

DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")

# Module-level state shared by B4–B6 (table, fix dialog, generate button).
STATE: dict = {
    "data_dir": None,      # folder for inputs, photos, output (app data, not the repo)
    "xlsx": None,          # path of the saved form sheet
    "zip": None,           # path of the saved photos zip
    "front": None,         # path of the saved front card image
    "back": None,          # path of the saved back card image
    "issue": "",           # issue date dd/mm/yyyy
    "issue1": "",          # first-stage issue date dd/mm/yyyy (empty = same as issue)
    "expiry": "",          # expiry date dd/mm/yyyy
    "rows": [],            # list of dicts from make_ids.load()
    "stats": {},           # load() stats: dups, total
    "photo_names": [],     # names inside the photos zip
    "busy": False,         # True while a read/generate job runs
    "page": 0,             # current page of the mapping table (0-based)
    "problems_only": False,  # table filter «المشاكل فقط»
    "only_new": True,      # «الجديدة والمعدّلة فقط»: skip students whose card already has the same data/photo
}

SETTINGS_FILE = "settings.json"
REMEMBER_KEYS = ("issue", "issue1", "expiry", "front", "back", "xlsx", "zip")
PAGE_SIZE = 25
_ZIP_THUMBS: dict = {}  # (zip path, photo name) -> JPEG bytes, filled as pages are shown


def problem_counts(rows: list) -> dict:
    """{"ok": students without problems, "bad": students with problems, "total": all}"""
    bad = sum(1 for r in rows if r.get("problems"))
    return {"ok": len(rows) - bad, "bad": bad, "total": len(rows)}


def filter_rows(rows: list, problems_only: bool = False) -> list:
    """The rows to show: all, or only those with problems (keeps the sheet order)."""
    return [r for r in rows if r.get("problems")] if problems_only else list(rows)


def page_count(n: int, size: int = PAGE_SIZE) -> int:
    return max(1, -(-n // size))


def page_slice(rows: list, page: int, size: int = PAGE_SIZE) -> tuple[list, int]:
    """(rows of the page, page number actually used - clamped to the valid range)."""
    page = min(max(int(page), 0), page_count(len(rows), size) - 1)
    return rows[page * size:(page + 1) * size], page


def _row_thumb_bytes(row: dict) -> bytes | None:
    """JPEG thumbnail of the photo a row uses now: uploaded > manual file > zip photo."""
    mk = _make_ids()
    if row.get("photo_bytes"):
        return mk.thumbnail_data(row["photo_bytes"])
    mp = row.get("manual_photo")
    if mp and os.path.isfile(mp):
        with open(mp, "rb") as f:
            return mk.thumbnail_data(f.read())
    name, zip_path = row.get("photo"), row.get("zip")
    if name and zip_path and os.path.isfile(zip_path):
        key = (zip_path, name)
        if key not in _ZIP_THUMBS:
            _ZIP_THUMBS[key] = mk.thumbnail(zip_path, name)
        return _ZIP_THUMBS[key]
    return None


def _thumb_src(row: dict) -> str | None:
    """data URL for ui.image, or None when the row has no readable photo."""
    try:
        data = _row_thumb_bytes(row)
    except Exception:  # a bad photo must not break the whole table
        return None
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii") if data else None


def _thumbs_for(rows: list) -> list:
    return [_thumb_src(r) for r in rows]


PHOTO_GRID_LIMIT = 40   # more thumbnails at once made the page reload with a big zip
IMAGE_EXT = (".png", ".jpg", ".jpeg")
FIX_FIELDS = (("name", "الاسم بالعربي"), ("name_en", "الاسم بالإنجليزي"),
              ("dob", "تاريخ الميلاد (يوم/شهر/سنة)"), ("dept", "القسم"), ("type", "نوع الدراسة"),
              ("address", "عنوان السكن"), ("stage", "المرحلة"), ("phone", "رقم الهاتف"))


def filter_photo_names(names: list, query: str, limit: int = PHOTO_GRID_LIMIT) -> list:
    """Photo file names that contain the search text, at most `limit`. Letters are compared after
    make_ids.norm (no tatweel/vowel marks, أ=ا, ة=ه, no spaces), so «اية سمير» finds «ايـَة سـَمير»;
    digits and other text still match as typed."""
    q = (query or "").strip().lower()
    if not q:
        return names[:limit]
    norm = _make_ids().norm
    nq = norm(q)
    return [n for n in names if q in n.lower() or (nq and nq in norm(n))][:limit]


def set_photo_choice(row: dict, name: str | None = None, data: bytes | None = None) -> None:
    """Use a zip photo (name) or an uploaded photo (data) for this row. Other photo sources are dropped
    so the choice is the one render() and the thumbnail use."""
    row["photo"] = name
    row["photo_bytes"] = data
    row["manual_photo"] = None


def _zip_thumb_src(zip_path: str, name: str) -> str | None:
    return _thumb_src({"photo": name, "zip": zip_path})


async def _pick_photo(row: dict, preview) -> None:
    """Dialog: search the photos zip (grid of thumbnails) or upload a photo for this student."""
    zip_path = STATE["zip"]
    if zip_path and not STATE["photo_names"]:   # zip remembered from last time: list it now
        try:
            STATE["photo_names"] = await run.io_bound(_make_ids().photo_names, zip_path)
        except Exception:
            pass
    names = STATE["photo_names"]
    with ui.dialog().props("persistent") as pick, ui.card().classes("w-[720px] max-w-[95vw]"):
        ui.label("اختيار صورة أخرى").classes("text-lg font-bold app-text-primary")
        grid = ui.row().classes("w-full gap-2 max-h-[50vh] overflow-auto")

        def choose(name: str | None, data: bytes | None = None) -> None:
            set_photo_choice(row, name, data)
            preview.set_source(_thumb_src(row) or "")
            pick.close()

        async def show_grid(text: str = "") -> None:
            shown = filter_photo_names(names, text)
            srcs = await run.io_bound(lambda: [_zip_thumb_src(zip_path, n) for n in shown]) if zip_path else []
            grid.clear()
            with grid:
                total = len(filter_photo_names(names, text, limit=10**9))
                ui.label(f"عرض {len(shown)} من {total} صورة" + ("؛ اكتب في البحث لتضييق النتائج"
                         if total > len(shown) else "")).classes("w-full app-caption")
                if not shown:
                    ui.label("لا توجد صور مطابقة").classes("app-caption")
                for n, src in zip(shown, srcs):
                    with ui.column().classes("w-24 items-center cursor-pointer") \
                            .on("click", lambda n=n: choose(n)):
                        if src:
                            ui.image(src).classes("w-24 h-28")
                        ui.label(n).classes("text-xs break-all text-center")

        async def on_upload(e) -> None:
            name, data = await read_upload(e)
            if not name.lower().endswith(IMAGE_EXT):
                ui.notify("اختر صورة PNG أو JPG", type="negative")
                return
            choose(None, data)
            ui.notify("تم اختيار الصورة المرفوعة", type="positive")

        search = ui.input("ابحث باسم الملف", placeholder="مثال: احمد",
                          on_change=lambda e: show_grid(e.value)).classes("w-full")
        with ui.row().classes("w-full items-center gap-4"):
            clear_when_done(ui.upload(label="أو ارفع صورة لهذا الطالب", auto_upload=True, on_upload=on_upload)
                            .props('accept=".png,.jpg,.jpeg" flat bordered').classes("flex-1"))
            ui.button("إغلاق", on_click=pick.close).props("flat")
    pick.open()
    await show_grid(search.value)


async def _open_fix(row: dict) -> None:
    """Dialog: edit the student's details and the photo; saving re-checks the row."""
    before = {key: row.get(key) for key, _label in FIX_FIELDS}   # to save only what changed
    with ui.dialog().props("persistent") as dlg, ui.card().classes("w-[760px] max-w-[95vw]"):
        ui.label(f"تعديل بيانات: {row.get('name') or ''}").classes("text-lg font-bold app-text-primary")
        ui.label(f"البريد: {row.get('email') or '—'}  (لا يُغيَّر)").classes("app-caption")
        inputs = {}
        with ui.row().classes("w-full gap-4"):
            for key, label in FIX_FIELDS:
                inputs[key] = UI.text_input(label, value=str(row.get(key) or ""))
        with ui.row().classes("w-full items-center gap-4 no-wrap"):
            src = _thumb_src(row)
            preview = ui.image(src or "").classes("w-24 h-28 shrink-0")
            if not src:
                preview.set_visibility(False)
            ui.button("اختيار صورة أخرى", icon="photo_library",
                      on_click=lambda: _pick_photo(row, preview)).props("flat")
            accept = ui.checkbox("قبول الصورة كما هي (تجاهل ملاحظات الخلفية والمقاس)",
                                 value=bool(row.get("photo_ok")))
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("إلغاء", on_click=dlg.close).props("flat")
            ui.button("حفظ", icon="save", on_click=lambda: _save_fix(row, inputs, dlg, accept.value, before))
    dlg.open()


async def _save_fix(row: dict, inputs: dict, dlg, photo_ok: bool = False, before: dict | None = None) -> None:
    row["photo_ok"] = bool(photo_ok)
    for key, _label in FIX_FIELDS:
        row[key] = (inputs[key].value or "").strip()
    try:   # kept on disk (corrections.xlsx, manual_photos, matches.csv) so a restart does not lose it
        await run.io_bound(_make_ids().save_fix, STATE["data_dir"], row, before or {})
    except PermissionError:
        ui.notify("تعذّر الحفظ: ملف التصحيحات مفتوح في Excel، أغلقه ثم احفظ مرة أخرى", type="negative")
        return
    except Exception as ex:
        ui.notify(f"تعذّر حفظ التعديل: {ex}", type="negative")
        return
    try:
        row["problems"] = await run.io_bound(_make_ids().recheck, row)
    except Exception as ex:
        ui.notify(f"تعذّر فحص البيانات: {ex}", type="negative")
        return
    dlg.close()
    ui.notify("تم حفظ بيانات الطالب" if not row["problems"] else "تم الحفظ، ما زالت هناك مشاكل", type="positive")
    _table.refresh()


def _make_ids():
    """Import tools/student_ids/make_ids.py by its path (it is not a package)."""
    global _mk
    if _mk is None:
        spec = importlib.util.spec_from_file_location("make_ids_screen_lib", str(_MAKE_IDS_PATH))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _mk = mod
    return _mk


def _ensure_data_dir() -> str:
    if STATE["data_dir"] is None:
        folder = str(data_path("student_ids"))
        os.makedirs(os.path.join(folder, "output"), exist_ok=True)
        STATE["data_dir"] = folder
        _restore_settings()
    return STATE["data_dir"]


def _settings_path() -> str:
    return os.path.join(STATE["data_dir"], SETTINGS_FILE)


def _restore_settings() -> None:
    """Load the remembered dates and file paths (files that still exist only)."""
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            saved = json.load(f)
    except (OSError, ValueError):
        return
    for k in REMEMBER_KEYS:
        v = saved.get(k)
        if k in ("front", "back", "xlsx", "zip"):
            if v and os.path.isfile(v):
                STATE[k] = v
        elif isinstance(v, str):
            STATE[k] = v


def _remember() -> None:
    """Write the dates and file paths next to the data so the next visit starts filled."""
    data = {k: STATE[k] for k in REMEMBER_KEYS}
    with open(_settings_path(), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _save_input(name: str, data: bytes, prefix: str = "") -> str:
    """Save an uploaded file in the data folder. Images are stored as front.<ext> / back.<ext>."""
    folder = _ensure_data_dir()
    ext = os.path.splitext(name)[1].lower()
    if prefix:
        for old in Path(folder).glob(prefix + ".*"):
            old.unlink(missing_ok=True)
        target = os.path.join(folder, prefix + ext)
    else:
        target = os.path.join(folder, os.path.basename(name))
    with open(target, "wb") as f:
        f.write(data)
    return target


def _valid_date(text: str) -> bool:
    return bool(DATE_RE.match((text or "").strip()))


def _set_date(key: str, value) -> None:
    STATE[key] = (value or "").strip()
    _remember()


async def _on_xlsx(e) -> None:
    name, data = await read_upload(e)
    if not name.lower().endswith(".xlsx"):
        ui.notify("اختر ملف Excel بامتداد xlsx", type="negative")
        return
    STATE["xlsx"] = _save_input(name, data)
    _remember()
    _show_chosen("xlsx")
    ui.notify(f"تم حفظ ملف الاستمارة: {name}", type="positive")


async def _on_zip(e) -> None:
    name, data = await read_upload(e)
    if not name.lower().endswith(".zip"):
        ui.notify("اختر ملف مضغوط للصور", type="negative")
        return
    STATE["zip"] = _save_input(name, data)
    _remember()
    _show_chosen("zip")
    try:
        mk = _make_ids()
        STATE["photo_names"] = await run.io_bound(mk.photo_names, STATE["zip"])
    except Exception as ex:  # a broken zip is reported in Arabic, not as a traceback
        STATE["photo_names"] = []
        ui.notify(f"تعذّر قراءة ملف الصور: {ex}", type="negative")
        return
    ui.notify(f"عدد الصور في الملف: {len(STATE['photo_names'])}", type="positive")


async def _on_image(e, prefix: str) -> None:
    name, data = await read_upload(e)
    if not name.lower().endswith((".png", ".jpg", ".jpeg")):
        ui.notify("اختر صورة PNG أو JPG", type="negative")
        return
    STATE[prefix] = _save_input(name, data, prefix=prefix)
    _show_chosen(prefix)
    if _PREVIEWS.get(prefix) is not None:
        _PREVIEWS[prefix].set_source(_card_src(STATE[prefix]) or "")
    _remember()
    ui.notify(f"تم حفظ صورة {'الوجه الأمامي' if prefix == 'front' else 'الوجه الخلفي'}", type="positive")


async def _read_files() -> None:
    """«قراءة الملفات»: read the form sheet and photos zip in a worker thread."""
    if STATE["busy"]:
        return
    if not STATE["xlsx"] or not STATE["zip"]:
        ui.notify("اختر ملف الاستمارة وملف الصور أولًا", type="warning")
        return
    STATE["busy"] = True
    ui.notify("جارٍ قراءة الملفات… قد يستغرق ذلك دقيقة", type="info")
    try:
        mk = _make_ids()
        stats: dict = {}
        rows = await run.io_bound(mk.load, STATE["xlsx"], STATE["zip"], STATE["data_dir"], True, stats)
        STATE["rows"] = rows
        STATE["stats"] = stats
        STATE["page"] = 0
        ui.notify(f"تمت القراءة: {len(rows)} طالبًا", type="positive")
        _table.refresh()
    except Exception as ex:
        ui.notify(f"تعذّرت القراءة: {ex}", type="negative")
    finally:
        STATE["busy"] = False


_FILE_LABELS: dict = {}  # «الملف المختار: …» under each upload box
_PREVIEWS: dict = {}     # small previews of the card's front and back faces


def _card_src(path: str | None) -> str | None:
    """data: URL of a saved card face (front/back image), or None when missing."""
    if not path or not os.path.isfile(path):
        return None
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    with open(path, "rb") as f:
        return f"data:image/{'jpeg' if ext in ('jpg', 'jpeg') else ext};base64," + base64.b64encode(f.read()).decode()


def _show_chosen(key: str) -> None:
    lbl = _FILE_LABELS.get(key)
    if lbl is not None:
        path = STATE.get(key)
        lbl.set_text(f"✔ الملف المختار: {os.path.basename(path)}" if path else "لم يُختر ملف بعد")


_WIDGETS: dict = {}  # the «إنشاء البطاقات» button and its spinner (set by build_student_ids_page)


def generate_error(rows: list, front, back, issue: str, issue1: str, expiry: str) -> str | None:
    """Arabic reason why cards cannot be made yet, or None when everything needed is there."""
    if not rows:
        return "اقرأ الملفات أولًا"
    if not front or not back:
        return "اختر صورة الوجه الأمامي وصورة الوجه الخلفي"
    if not _valid_date(issue) or not _valid_date(expiry):
        return "اكتب تاريخ الإصدار وتاريخ الانتهاء بالشكل يوم/شهر/سنة"
    if issue1 and not _valid_date(issue1):
        return "تاريخ إصدار المرحلة الأولى غير صحيح (يوم/شهر/سنة)"
    return None


def _set_busy(flag: bool) -> None:
    STATE["busy"] = flag
    btn, spin = _WIDGETS.get("generate"), _WIDGETS.get("spinner")
    if btn is not None:
        btn.set_enabled(not flag)
    if spin is not None:
        spin.set_visibility(flag)


async def _generate() -> None:
    """«إنشاء البطاقات»: draw the cards of the rows without problems and deliver the PDF and report."""
    from nicegui_ui.state import require_right
    if not require_right("student_ids:generate"):
        return
    if STATE["busy"]:
        return
    err = generate_error(STATE["rows"], STATE["front"], STATE["back"],
                         STATE["issue"], STATE["issue1"], STATE["expiry"])
    if err:
        ui.notify(err, type="warning")
        return
    _set_busy(True)
    try:
        mk = _make_ids()
        out_dir = os.path.join(STATE["data_dir"], "output")
        res = await run.io_bound(mk.render, STATE["rows"], STATE["issue"], STATE["issue1"], STATE["expiry"],
                                 STATE["data_dir"], out_dir, STATE["front"], STATE["back"],
                                 bool(STATE["only_new"]))
    except Exception as ex:
        ui.notify(f"تعذّر إنشاء البطاقات: {ex}", type="negative")
        return
    finally:
        _set_busy(False)

    made, failed = res.get("made", 0), res.get("failed", 0)
    summary = f"تم إنشاء {made} بطاقة"
    if failed:
        summary += f"؛ {failed} طالبًا بمشاكل لم تُنشأ بطاقاتهم (انظر التقرير)"
    if not res.get("pdf"):
        msg = "لا توجد بطاقات جديدة للإنشاء" if not failed else summary
        if res.get("already"):
            msg += f"؛ {res['already']} بطاقة صُنعت سابقًا بالبيانات نفسها (أزل علامة «الجديدة والمعدّلة فقط» لطباعتها)"
        ui.notify(msg, type="warning")
    else:
        deliver_file(Path(res["pdf"]).read_bytes(), "cards_print.pdf", title=summary, auto_open=False)
    if res.get("report") and os.path.isfile(res["report"]):
        deliver_file(Path(res["report"]).read_bytes(), "report.xlsx", title="تقرير الهويات",
                     show_modal=False)


def _set_page(page: int) -> None:
    STATE["page"] = page
    _table.refresh()


def _set_problems_only(value: bool) -> None:
    STATE["problems_only"] = bool(value)
    STATE["page"] = 0
    _table.refresh()


def _student_row(r: dict, src: str | None) -> None:
    with ui.card().classes("w-full flex-row items-center gap-4 no-wrap"):
        if src:
            ui.image(src).classes("w-16 h-20 shrink-0")
        else:
            ui.label("بلا صورة").classes("w-16 h-20 shrink-0 app-caption text-center")
        with ui.column().classes("flex-1 gap-1"):
            ui.label(r.get("name") or "—").classes("font-bold app-text-primary")
            ui.label(f"{r.get('name_en') or ''}  ·  {r.get('email') or ''}").classes("app-caption")
            ui.label(f"القسم: {r.get('dept') or '—'}  ·  نوع الدراسة: {r.get('type') or '—'}  ·  "
                     f"المرحلة: {r.get('stage') or '—'}").classes("app-caption")
            ui.label(f"تاريخ الميلاد: {r.get('dob') or '—'}  ·  الهاتف: {r.get('phone') or '—'}") \
                .classes("app-caption")
            ui.label(f"الرقم: {r.get('key') or '—'}  ·  صف الاستمارة: {r.get('row') or '—'}  ·  "
                     f"ملف الصورة: {r.get('photo') or 'لا توجد'}").classes("app-caption").props("dir=auto")
            for p in r.get("problems") or []:
                ui.label("• " + p).classes("text-red-600 text-sm")
        ui.button("تعديل", icon="edit", on_click=lambda r=r: _open_fix(r)).props("flat")


@ui.refreshable
async def _table() -> None:
    """The mapping table: one page (25 students) at a time, thumbnails loaded for that page only."""
    rows = STATE["rows"]
    if not rows:
        ui.label("لم تُقرأ الملفات بعد.").classes("app-caption")
        return
    counts = problem_counts(rows)
    with ui.row().classes("w-full items-center gap-4"):
        ui.label(f"سليم {counts['ok']} / مشاكل {counts['bad']}").classes("font-bold app-text-primary")
        ui.checkbox("المشاكل فقط", value=STATE["problems_only"],
                    on_change=lambda e: _set_problems_only(e.value))

    view = filter_rows(rows, STATE["problems_only"])
    shown, page = page_slice(view, STATE["page"])
    STATE["page"] = page
    thumbs = await run.io_bound(_thumbs_for, shown)
    if not shown:
        ui.label("لا يوجد طلبة بمشاكل.").classes("app-caption")
    for r, src in zip(shown, thumbs):
        _student_row(r, src)

    last = page_count(len(view))
    with ui.row().classes("w-full items-center justify-center gap-4"):
        ui.button("السابق", icon="chevron_right", on_click=lambda: _set_page(page - 1)) \
            .props(f'flat disable={"true" if page == 0 else "false"}')
        ui.label(f"صفحة {page + 1} من {last}").classes("app-caption")
        ui.button("التالي", icon="chevron_left", on_click=lambda: _set_page(page + 1)) \
            .props(f'flat disable={"true" if page >= last - 1 else "false"}')


def build_student_ids_page() -> None:
    """The «هويات الطلبة» page: pick the files, set the dates, read the sheet."""
    _ensure_data_dir()
    with UI.card():
        ui.label("هويات الطلبة").classes("text-lg font-bold app-text-primary")
        ui.label("اختر ملف الاستمارة (xlsx) وملف الصور (مضغوط) ثم اضبط التواريخ واضغط «قراءة الملفات».") \
            .classes("app-caption")

        # 2026-12-17 (user): the card faces rarely change -> small previews on top with «تغيير» under
        # them (upload boxes hidden until pressed, shown when a face is missing); the files of each
        # batch (form sheet + photos zip) below.
        with ui.row().classes("w-full gap-4 items-start"):
            for key, title in (("front", "الوجه الأمامي"), ("back", "الوجه الخلفي")):
                with ui.column().classes("items-center gap-1"):
                    ui.label(title).classes("app-caption font-bold")
                    _PREVIEWS[key] = ui.image(_card_src(STATE.get(key)) or "") \
                        .classes("w-64 h-40 rounded border border-[var(--border-default)]") \
                        .props("fit=contain")
                    _FILE_LABELS[key] = ui.label("").classes("app-caption").props("dir=auto")
                    _show_chosen(key)
        faces_box = ui.row().classes("w-full gap-4 items-start")
        faces_box.set_visibility(not (STATE.get("front") and STATE.get("back")))
        with faces_box:
            clear_when_done(ui.upload(label="صورة الوجه الأمامي", auto_upload=True,
                                      on_upload=lambda e: _on_image(e, "front"))
                            .props('accept=".png,.jpg,.jpeg" flat bordered').classes("flex-1 min-w-[260px]"))
            clear_when_done(ui.upload(label="صورة الوجه الخلفي", auto_upload=True,
                                      on_upload=lambda e: _on_image(e, "back"))
                            .props('accept=".png,.jpg,.jpeg" flat bordered').classes("flex-1 min-w-[260px]"))
        UI.ghost_button("تغيير صورتي البطاقة", icon="edit",
                        on_click=lambda: faces_box.set_visibility(not faces_box.visible))

        ui.separator()
        with ui.row().classes("w-full gap-4 items-start"):
            with ui.column().classes("flex-1 min-w-[260px]"):
                clear_when_done(ui.upload(label="ملف الاستمارة (xlsx)", auto_upload=True,
                                          on_upload=_on_xlsx).props('accept=".xlsx" flat bordered').classes("w-full"))
                _FILE_LABELS["xlsx"] = ui.label("").classes("app-caption font-bold").props("dir=auto")
                _show_chosen("xlsx")
            with ui.column().classes("flex-1 min-w-[260px]"):
                clear_when_done(ui.upload(label="ملف الصور (مضغوط)", auto_upload=True,
                                          on_upload=_on_zip).props('accept=".zip" flat bordered').classes("w-full"))
                _FILE_LABELS["zip"] = ui.label("").classes("app-caption font-bold").props("dir=auto")
                _show_chosen("zip")

        with ui.row().classes("w-full gap-4"):
            UI.text_input("تاريخ الإصدار (يوم/شهر/سنة)", value=STATE["issue"], placeholder="23/11/2026",
                          on_change=lambda e: _set_date("issue", e.value))
            UI.text_input("تاريخ إصدار المرحلة الأولى (اختياري)", value=STATE["issue1"],
                          placeholder="23/11/2026", on_change=lambda e: _set_date("issue1", e.value))
            UI.text_input("تاريخ الانتهاء (يوم/شهر/سنة)", value=STATE["expiry"], placeholder="30/09/2027",
                          on_change=lambda e: _set_date("expiry", e.value))

        with ui.row().classes("w-full items-center gap-4"):
            UI.primary_button("قراءة الملفات", icon="upload_file", on_click=_read_files)
            _WIDGETS["generate"] = UI.primary_button("إنشاء البطاقات", icon="print", on_click=_generate)
            ui.checkbox("البطاقات الجديدة والمعدّلة فقط", value=STATE["only_new"],
                        on_change=lambda e: STATE.update(only_new=bool(e.value)))
            _WIDGETS["spinner"] = ui.spinner(size="md").classes("app-caption")
            _WIDGETS["spinner"].set_visibility(STATE["busy"])
            _WIDGETS["generate"].set_enabled(not STATE["busy"])

        ui.label("«إنشاء البطاقات» يصنع ملف PDF بحجم A4 (8 بطاقات في الصفحة: الوجوه الأمامية ثم الخلفية "
                 "معكوسة للطباعة على الوجهين). افتحه واطبعه على A4 بمقياس 100% (الحجم الفعلي).")             .classes("app-caption")
        with ui.column().classes("w-full gap-2"):
            _table()
