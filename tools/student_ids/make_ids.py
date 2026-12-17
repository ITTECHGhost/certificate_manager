"""Make temporary student ID cards from the Google-Form sheet + Drive photos zip.

Data lives OUTSIDE the repo (real student data): F:\\CR_PY\\student_ids_data
  *.xlsx  form responses   *.zip  Drive photos   front.*  back.*  card images
Usage:
  py -3 tools\\student_ids\\make_ids.py --issue 23/11/2026 --expiry 30/09/2027
Each run makes cards only for NEW students or students whose data/photo changed
(report.xlsx sheet 1 = issued cards; delete report.xlsx to redo all). The exe asks
for the .xlsx and .zip (Cancel = newest in its folder) and the dates (first stage
may have its own issue date). Photos matched by upload time, name, English name,
email and phone.
Output in <data>\\output: new_<date>\\ (this run's cards + cards_print.pdf, A4,
8 per page, fronts then mirrored backs for duplex), cards\\ (everyone's latest card),
matches.csv (submission -> photo, editable), report.xlsx (issued cards,
problems with Arabic reasons + suggested photos, this run). Fixes without resubmitting: corrections.xlsx (email | column |
value) and manual_photos\\<email>.jpg. Columns are found by header text.
"""
import argparse
import csv
import glob
import io
import os
import re
import sys
import zipfile
from datetime import datetime, timedelta

import arabic_reshaper
import openpyxl
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont, ImageOps

try:  # iPhone photos
    from pillow_heif import register_heif_opener
    register_heif_opener()
except ImportError:
    pass

DATA = r"F:\CR_PY\student_ids_data"
try:  # Arabic file names in the console window
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
FROZEN = getattr(sys, "frozen", False)   # running as make_ids.exe
if FROZEN:  # exe: data files sit next to the exe
    DATA = os.path.dirname(sys.executable)


def newest(folder, pattern):
    files = [f for f in glob.glob(os.path.join(folder, pattern))
             if not os.path.basename(f).startswith("~$")
             and os.path.basename(f).lower() not in ("corrections.xlsx", "problems.xlsx")]
    if not files:
        sys.exit(f"لم يتم العثور على ملف {pattern} في {folder}")
    return max(files, key=os.path.getmtime)
FONT_AR = r"C:\Windows\Fonts\tahomabd.ttf"
FONT_EN = r"C:\Windows\Fonts\arialbd.ttf"

# Layout for the 1063x650 front image: value boxes (left, top, right, bottom)
BOXES = [(272, 218, 828, 268), (272, 280, 828, 328), (272, 340, 828, 388),
         (272, 400, 828, 450), (272, 464, 828, 514), (272, 526, 828, 576)]
PHOTO = (36, 212, 250, 468)           # inside the purple frame
DEPT_BOX = (40, 592, 372, 650)        # left of "قسم", white text, right-aligned
TYPE_BOX = (480, 592, 858, 650)       # left of "نوع الدراسة", white text, right-aligned
TEXT = (40, 20, 60)
STAGE_BOX = (658, 140, 876, 198)      # right of "هوية الطالب المؤقتة"
STAGE_COLOR = (104, 10, 63)           # same purple as the title

# header keywords -> row tuple order (ts, ar, en, dob, dept, type, addr, stage, email, phone)
COLS = [("timestamp", "الطابع الزمني"), ("بالعربي",), ("بالانجليزي", "بالإنجليزي"),
        ("مواليد", "الميلاد"), ("القسم",), ("نوع الدراسة",), ("السكن", "العنوان"),
        ("المرحلة",), ("email",), ("هاتف", "phone", "موبايل", "جوال", "رقم")]
REQUIRED = [(1, "الاسم العربي"), (2, "الاسم الإنجليزي"), (3, "تاريخ الميلاد"),
            (4, "القسم"), (5, "نوع الدراسة"), (6, "العنوان"), (7, "المرحلة الدراسية")]
MIN_W, MIN_H = 300, 400        # photo pixels
# Arabic + Persian/Iraqi letters (\u0686 \u06AF \u067E \u06A4 \u0698) + presentation forms (\uFDF2)
AR_RE = re.compile(r"^[\u0621-\u0652\u0640\u0670-\u06D3\uFB50-\uFDFF\uFE70-\uFEFF\s]+$")
EN_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]*$")


def ar(s):
    return get_display(arabic_reshaper.reshape(s))


def fit_font(path, text, max_w, size):
    while size > 12:
        f = ImageFont.truetype(path, size)
        if f.getlength(text) <= max_w:
            return f
        size -= 1
    return ImageFont.truetype(path, size)


def draw_in(d, box, text, arabic, fill=TEXT, size=30, align="right"):
    if not text:
        return
    txt = ar(text) if arabic else text
    f = fit_font(FONT_AR if arabic else FONT_EN, txt, box[2] - box[0] - 24, size)
    w = f.getlength(txt)
    x = box[2] - 12 - w if align == "right" else (box[0] + box[2] - w) / 2
    d.text((x, (box[1] + box[3]) / 2), txt, font=f, fill=fill, anchor="lm")


def fmt_date(v):
    if isinstance(v, datetime):
        return v.strftime("%d/%m/%Y")
    return str(v or "").strip()


def cover(img, w, h):
    img = ImageOps.exif_transpose(img).convert("RGB")
    # keep the top part (faces) when cropping tall photos
    return ImageOps.fit(img, (w, h), Image.LANCZOS, centering=(0.5, 0.3))


def find_cols(header):
    hdr = [str(h or "").strip().lower() for h in header]
    idx = []
    for keys in COLS:
        idx.append(next((i for i, h in enumerate(hdr) if any(k in h for k in keys)), None))
    for n in range(8):
        if idx[n] is None and n != 6:
            sys.exit(f"column not found: {COLS[n][0]}")
    return idx


def parse_dob(v):
    if isinstance(v, datetime):
        return v
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(v or "").strip(), f)
        except ValueError:
            pass
    return None


LATIN_RE = re.compile(r"[A-Za-z]")
ARABIC_RE = re.compile(r"[\u0600-\u06FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def clean_names(r):
    """small fixes the student should not be bothered with: ’ -> ', _ -> space, extra spaces"""
    r[1] = " ".join(str(r[1] or "").split())
    e = str(r[2] or "").replace("’", "'").replace("‘", "'").replace("`", "'").replace("_", " ")
    r[2] = " ".join(e.split())


def check_data(r):
    why = [f"حقل {label} فارغ" for n, label in REQUIRED if not str(r[n] or "").strip()]
    a, e = str(r[1] or "").strip(), str(r[2] or "").strip()
    if a and LATIN_RE.search(a):
        why.append("الاسم العربي يحتوي على حروف إنجليزية، اكتبه بالعربي فقط")
    elif a and not AR_RE.match(a):
        why.append("الاسم العربي يجب أن يكون بحروف عربية فقط")
    if e and ARABIC_RE.search(e):
        why.append("الاسم الإنجليزي يحتوي على حروف عربية، اكتبه بالإنجليزي فقط")
    elif e and not EN_RE.match(e):
        why.append("الاسم الإنجليزي يجب أن يكون بحروف إنجليزية فقط")
    t = str(r[5] or "")
    if "," in t or "،" in t or ("صباح" in t and "مسائ" in t):
        why.append("اختر نوع دراسة واحد فقط (صباحية أو مسائية)")
    if r[3]:
        d = parse_dob(r[3])
        age = (datetime.now() - d).days / 365.25 if d else -1
        if not 15 <= age <= 70:
            why.append("تاريخ الميلاد غير صحيح")
    return why


def white_ratio(img):
    """share of near-white pixels in the top strip and the two upper side edges"""
    sm = img.convert("RGB").resize((60, 80))
    px = sm.load()
    pts = [(x, y) for x in range(60) for y in range(6)]
    pts += [(x, y) for x in list(range(5)) + list(range(55, 60)) for y in range(6, 45)]
    ok = sum(1 for p in pts if min(px[p]) >= 180 and max(px[p]) - min(px[p]) <= 35)
    return ok / len(pts)


def trim_bars(img):
    """cut black bars of phone screenshots (photo shown in the middle of a black screen)"""
    g = img.convert("L")
    w, h = g.size
    px = g.resize((max(1, w // 4), max(1, h // 4))).load()
    sw, sh = max(1, w // 4), max(1, h // 4)

    def bar(vals):  # screen bar: almost all pixels pure black (clothes have lighter folds)
        return sum(1 for v in vals if v > 40) <= len(vals) * 0.03

    def dark_row(y):
        return bar([px[x, y] for x in range(sw)])

    def dark_col(x):
        return bar([px[x, y] for y in range(sh)])
    top = next((y for y in range(sh) if not dark_row(y)), 0)
    bot = next((y for y in range(sh - 1, -1, -1) if not dark_row(y)), sh - 1)
    left = next((x for x in range(sw) if not dark_col(x)), 0)
    right = next((x for x in range(sw - 1, -1, -1) if not dark_col(x)), sw - 1)
    if (bot - top) < sh * 0.2 or (right - left) < sw * 0.2:
        return img  # mostly dark photo: leave it, the checks will reject it
    return img.crop((left * 4 + 2, top * 4 + 2, (right + 1) * 4 - 2, (bot + 1) * 4 - 2))


def check_photo(data):
    """data = photo file bytes or None. returns (image or None, [reasons])"""
    if not data:
        return None, ["لم يتم العثور على صورة للطالب"]
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        img.load()
        img = trim_bars(img)
    except Exception:
        return None, ["ملف الصورة تالف أو بصيغة غير مدعومة (أرسل JPG)"]
    why = []
    w, h = img.size
    if w > h * 1.4:  # square / slightly wide crops fine
        why.append("الصورة يجب أن تكون طولية (عمودية) وليست عرضية")
    if h > w * 2:  # cut-out narrow photos: face ends up cut on the card
        why.append("الصورة ضيقة ومقصوصة، أرسل صورة كاملة يظهر فيها الوجه والكتفان")
    if w < MIN_W or h < MIN_H:
        why.append("دقة الصورة صغيرة جداً")
    if white_ratio(img) < 0.6:
        why.append("خلفية الصورة يجب أن تكون بيضاء")
    return img, why


_TR = str.maketrans("أإآةىؤئیک", "اااهيوييك")   # + Persian yeh/keheh
# tatweel «ـ» counts as a letter in Python and the vowel marks «َ ُ ِ ّ ْ» are dropped by isalpha only
# partly: names like «ايـَة سـَمير» (Google account names) then matched nothing (2026-12-17)
_MARKS = re.compile("[ـً-ٰٟ]")


def norm(s):
    return "".join(c for c in _MARKS.sub("", str(s or "")).lower().translate(_TR) if c.isalpha())


def uploader_of(n):
    """Drive names uploads 'original name - Google account name.ext'"""
    return os.path.splitext(n.split("/")[-1])[0].rsplit(" - ", 1)[-1]


def sim(names, uploader):
    import difflib
    u = norm(uploader)
    if len(u) < 3:
        return 0.0
    # compare uploader name with the same-length start of each student name
    return max(difflib.SequenceMatcher(None, u, norm(x)[:len(u) + 2]).ratio() for x in names)


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def digits(s):
    return re.sub(r"\D", "", str(s or "").translate(DIGITS))


def match_score(r, n):
    """how likely zip photo n belongs to row r: phone or email in the file name = sure,
    else likeness of the uploader name to the Arabic name, English name or email name"""
    fname = os.path.basename(n)
    ph = digits(r[9])
    if len(ph) >= 8 and ph[-8:] in digits(fname):
        return 1.0
    em = re.sub(r"[^a-z]", "", str(r[8] or "").split("@")[0].lower())
    if len(em) >= 5 and em in norm(fname):
        return 1.0
    return sim((r[1], r[2], em), uploader_of(n))


def match_photos(rows, zf, taken=()):
    """Drive zip times are upload times in another zone (whole-hour offset),
    a few seconds to minutes before the form timestamp. Pick the offset that
    matches most rows, then the closest earlier unused photo for each row."""
    infos = [i for i in zf.infolist() if not i.is_dir()]
    times = [(datetime(*i.date_time), i.filename) for i in infos if i.filename not in taken]
    best = None
    for h in range(-14, 15):
        pairs = []
        for idx, r in enumerate(rows):
            t = r[0] - timedelta(hours=h)
            for zt, n in times:
                sec = (t - zt).total_seconds()
                if -5 <= sec <= 900:
                    s = match_score(r, n)
                    pairs.append((sec - (600 * s if s > 0.6 else 0), idx, n))
        used, res = set(), {}
        for _, idx, n in sorted(pairs):  # best pairs first (time + name)
            if idx not in res and n not in used:
                res[idx] = n
                used.add(n)
        if best is None or len(res) > len(best):
            best = res
    # 2nd pass: photo uploaded long before the form was sent -> match by uploader name only
    used = set(best.values())
    for idx, r in enumerate(rows):
        if idx in best:
            continue
        cands = []
        for zt, n in times:
            if n in used:
                continue
            s = match_score(r, n)
            if s >= 0.85:
                cands.append((s, n))
        if cands:
            n = max(cands)[1]
            best[idx] = n
            used.add(n)
    return best


def _col_index(header):
    """corrections.xlsx column text (header words) -> row tuple index, None when unknown"""
    h = str(header).strip().lower()
    n = next((n for n, keys in enumerate(COLS) if any(k in h or h in k for k in keys)), None)
    if n is None and "الاسم" in h:  # plain "الاسم" = Arabic name
        n = 2 if ("انجليزي" in h or "إنجليزي" in h or "english" in h) else 1
    return n


def read_corrections(path):
    """corrections.xlsx: email | column (header words, e.g. نوع الدراسة) | new value"""
    if not os.path.exists(path):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "تصحيحات"
        ws.sheet_view.rightToLeft = True
        ws.append(["البريد الإلكتروني", "العمود", "القيمة الجديدة"])
        ws.append(["example@gmail.com", "نوع الدراسة", "المسائية"])
        for col, w in zip("ABC", (34, 24, 40)):
            ws.column_dimensions[col].width = w
        wb.save(path)
        return []
    ws = openpyxl.load_workbook(path).active
    out = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if not r or not r[0] or not r[1] or str(r[0]).startswith("example@"):
            continue
        n = _col_index(r[1])
        if n is None or n in (0, 8):
            print("  ! corrections.xlsx: unknown column:", r[1])
            continue
        out.append((str(r[0]).strip().lower(), n, r[2]))
    return out


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write_csv(path, header, rows):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


ISSUED_SHEET = "الهويات الصادرة"
ISSUED_COLS = [("email", "البريد الإلكتروني"), ("name", "الاسم"), ("name_en", "الاسم الإنجليزي"),
               ("phone", "رقم الهاتف"), ("stage", "المرحلة"), ("dept", "القسم"), ("type", "نوع الدراسة"),
               ("submitted", "وقت الاستمارة"), ("sig", "بصمة البيانات"), ("card", "ملف الهوية"),
               ("made", "تاريخ الإصدار"), ("photo", "الصورة")]


def read_issued(report, old_csv):
    """master list of students who already have a card (sheet 1 of report.xlsx)"""
    if os.path.exists(report):
        wb = openpyxl.load_workbook(report)
        if ISSUED_SHEET in wb.sheetnames:
            out = {}
            for r in wb[ISSUED_SHEET].iter_rows(min_row=2, values_only=True):
                x = {k: ("" if v is None else str(v)) for (k, _), v in zip(ISSUED_COLS, r)}
                if x["email"]:
                    out[x["email"]] = x
            return out
    return {x["email"]: dict(x, sig="") for x in read_csv(old_csv)}  # older runs


def sheet(wb, title, header, rows, widths):
    ws = wb.create_sheet(title)
    ws.sheet_view.rightToLeft = True
    ws.append(header)
    for r in rows:
        ws.append(["" if v is None else str(v) for v in r])
    for i, w in enumerate(widths):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
    ws.freeze_panes = "A2"


def write_report(path, issued, problems, new_rows):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    sheet(wb, ISSUED_SHEET, [h for _, h in ISSUED_COLS],
          [[x.get(k, "") for k, _ in ISSUED_COLS] for x in issued.values()],
          (30, 28, 30, 15, 12, 24, 12, 20, 14, 40, 18, 50))
    sheet(wb, "مشاكل", ["الصف", "الاسم", "البريد الإلكتروني", "رقم الهاتف", "سبب الرفض", "صور مقترحة"],
          problems, (6, 30, 30, 16, 80, 60))
    sheet(wb, "هذه الدفعة", ["الاسم", "البريد الإلكتروني", "المرحلة", "جديد/تحديث", "ملف الهوية"],
          new_rows, (30, 30, 12, 12, 40))
    wb.save(path)


def pick(title, kind, folder, default):
    """exe: let the user choose the file (Cancel = the newest one in the folder)"""
    if not FROZEN:
        return default
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        f = filedialog.askopenfilename(title=title, initialdir=folder, filetypes=[kind])
        root.destroy()
        return f or default
    except Exception:
        return default


def is_first_stage(v):
    v = str(v or "")
    return "الاولى" in v or "الأولى" in v or "الأول" in v.split()[-1:] or v.strip() in ("1", "اولى", "أولى")


IMG_EXT = (".jpg", ".jpeg", ".png", ".heic", ".webp")
FIELDS = ("ts", "name", "name_en", "dob", "dept", "type", "address", "stage", "email", "phone")


def _tup(row):
    """row dict -> the list layout the check functions use (ts, ar, en, dob, dept, type, addr, stage, email, phone)"""
    r = [row.get(k) for k in FIELDS]
    r[3] = fmt_date(r[3])
    return r


def photo_names(zip_path):
    """image file names inside the photos zip (sorted)"""
    with zipfile.ZipFile(zip_path) as zf:
        return sorted(n for n in zf.namelist() if not n.endswith("/") and n.lower().endswith(IMG_EXT))


def thumbnail_data(data, size=160):
    """photo bytes -> small JPEG bytes (grey square when the file cannot be read)"""
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        img = img.convert("RGB")
        img.thumbnail((size, size), Image.LANCZOS)
    except Exception:
        img = Image.new("RGB", (size, size), (220, 220, 220))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return buf.getvalue()


def thumbnail(zip_path, name, size=160):
    """JPEG bytes of one photo from the zip"""
    with zipfile.ZipFile(zip_path) as zf:
        return thumbnail_data(zf.read(name), size)


def _manual_file(manual_dir, sid, email):
    for f in glob.glob(os.path.join(manual_dir, "*")):
        if os.path.splitext(os.path.basename(f))[0].strip().lower() in (sid, email):
            return f
    return None


def load(xlsx_path, zip_path, data_dir, check_photos=True, stats=None):
    """Read the form sheet + photos zip -> one dict per student (latest submission).
    keys: key, skey, row (excel row), zip, ts (datetime), name, name_en, dob (text), dept, type,
    address, stage, email, phone, photo (zip name or None), photo_label, manual_photo (path or None),
    photo_bytes (None; set by the UI for an uploaded photo), score (0..1), problems [Arabic],
    suggested [zip file names, only when no photo]. check_photos=False skips the photo checks (fast).
    stats (dict, optional) receives dups (older submissions dropped) and total."""
    out = os.path.join(data_dir, "output")
    os.makedirs(os.path.join(out, "cards"), exist_ok=True)
    manual = os.path.join(data_dir, "manual_photos")
    os.makedirs(manual, exist_ok=True)

    ws = openpyxl.load_workbook(xlsx_path).active
    cols = find_cols(next(ws.iter_rows(max_row=1, values_only=True)))
    if cols[8] is None:
        print("  ! no 'Email address' column - students told apart by Arabic name")
    rows = [[r[c] if c is not None else None for c in cols]
            for r in ws.iter_rows(min_row=2, values_only=True)]
    xrow = [i + 2 for i, r in enumerate(ws.iter_rows(min_row=2, values_only=True)) if r[cols[0]] and r[cols[1]]]
    rows = [r for r in rows if r[0] and r[1]]

    with zipfile.ZipFile(zip_path) as zf:
        znames = set(zf.namelist())
        issued = read_issued(os.path.join(out, "report.xlsx"), os.path.join(out, "issued.csv"))
        for r in rows:
            clean_names(r)

        # who is who: same email, or the same Arabic name as an earlier submission / issued card
        names = {norm(x["name"]): em for em, x in issued.items() if x.get("name")}
        sid = {}
        for i in sorted(range(len(rows)), key=lambda i: rows[i][0]):
            r = rows[i]
            em = str(r[8] or "").strip().lower()
            nm = norm(r[1])
            if em and em in issued:
                sid[i] = em
            elif nm in names:
                sid[i] = names[nm]  # same student, other email / no email
            else:
                sid[i] = em or " ".join(str(r[1]).split())
            names.setdefault(nm, sid[i])

        # corrections typed by staff (by the student's email)
        for em, n, val in read_corrections(os.path.join(data_dir, "corrections.xlsx")):
            for i, r in enumerate(rows):
                if sid[i] == em or str(r[8] or "").strip().lower() == em:
                    r[n] = val
                    if n in (1, 2):
                        clean_names(r)

        # photo matches: saved by submission (student + time); edited/kept ones win, new rows matched
        def skey(i):
            return f"{sid[i]}|{rows[i][0]:%Y-%m-%d %H:%M:%S}"
        mcsv = os.path.join(out, "matches.csv")
        saved = {m["key"]: m["photo"] for m in read_csv(mcsv) if m.get("key") and m.get("photo") in znames}
        # photos already on other students' cards are never matched again
        mine = {sid[i] for i in range(len(rows))}
        taken = {x.get("photo") for em, x in issued.items() if em not in mine and x.get("photo")}
        auto = match_photos(rows, zf, taken)
        if rows and len(auto) < len(rows) * 0.5:
            # most rows have no photo: probably the zip of another form -> trust name matches only
            print(f"  ! only {len(auto)} of {len(rows)} students found a photo - is this the right zip"
                  " for this sheet? (only photos whose name fits are used)")
            auto = {i: n for i, n in auto.items() if match_score(rows[i], n) >= 0.6}
        matches = {i: saved.get(skey(i)) or auto.get(i, "") for i in range(len(rows))}
        write_csv(mcsv, ["key", "name", "photo"],
                  [[skey(i), r[1], matches[i]] for i, r in enumerate(rows)])
        used = set(matches.values())

        def candidates(r):
            first = norm(str(r[1]).split()[0]) if str(r[1]).split() else ""

            def score(n):  # same first name counts too (photo sent from a relative's account)
                s = match_score(r, n)
                up = uploader_of(n).split()
                return max(s, 0.6) if up and first and norm(up[0]) == first else s
            sc = sorted(((score(n), n) for n in znames
                         if n not in used and n not in taken and not n.endswith("/")), reverse=True)
            return [n for s, n in sc[:3] if s >= 0.4]

        # one row per student: the latest submission
        latest = {}
        for i, r in enumerate(rows):
            if sid[i] not in latest or r[0] >= rows[latest[sid[i]]][0]:
                latest[sid[i]] = i

        result, dups = [], 0
        for i, r in enumerate(rows):
            if latest[sid[i]] != i:
                dups += 1
                continue
            mp = _manual_file(manual, sid[i], str(r[8] or "").strip().lower())
            name = matches[i]
            if not name:  # an earlier submission of the same student
                prev = [matches[j] for j in range(len(rows)) if sid[j] == sid[i] and matches[j]]
                name = prev[-1] if prev else ""
            if not name and not mp:  # the photo already used on this student's earlier card
                card_photo = (issued.get(sid[i]) or issued.get(str(r[8] or "").strip().lower()) or {}).get("photo")
                if card_photo in znames:
                    name = card_photo
            data, label = None, ""
            if mp:
                label = f"manual:{os.path.basename(mp)}:{os.path.getmtime(mp):.0f}"
                if check_photos:
                    with open(mp, "rb") as fh:
                        data = fh.read()
            elif name:
                label = name
                if check_photos:
                    data = zf.read(name)
            why = check_data(r)
            if check_photos:
                why += check_photo(data)[1]
            row = dict(zip(FIELDS, r))
            row["dob"] = fmt_date(r[3])
            for k in ("name", "name_en", "dept", "type", "address", "stage", "email", "phone"):
                row[k] = "" if row[k] is None else str(row[k]).strip() if k != "name" else row[k]
            row.update(key=sid[i], skey=skey(i), row=xrow[i], zip=zip_path,
                       photo=name or None, photo_label=label, manual_photo=mp, photo_bytes=None,
                       score=1.0 if mp else (match_score(r, name) if name else 0.0),
                       problems=why, suggested=candidates(r) if not (name or mp) else [])
            result.append(row)
    if stats is not None:
        stats.update(dups=dups, total=len(rows))
    return result


# «تعديل» dialog fields -> column text written to corrections.xlsx (read back by _col_index)
FIX_COLS = {"name": "الاسم بالعربي", "name_en": "الاسم بالإنجليزي", "dob": "تاريخ الميلاد",
            "dept": "القسم", "type": "نوع الدراسة", "address": "عنوان السكن", "stage": "المرحلة",
            "phone": "رقم الهاتف"}


def _set_corrections(path, email, changes):
    """write {column index: value} for one student into corrections.xlsx (same email+column = update)"""
    read_corrections(path)  # creates the file with its header when missing
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    for n, (label, val) in changes.items():
        for r in ws.iter_rows(min_row=2):
            if str(r[0].value or "").strip().lower() == email and r[1].value and _col_index(r[1].value) == n:
                r[2].value = val
                break
        else:
            ws.append([email, label, val])
    wb.save(path)


def _set_match(out_dir, skey, photo):
    mcsv = os.path.join(out_dir, "matches.csv")
    saved = read_csv(mcsv)
    for m in saved:
        if m.get("key") == skey:
            m["photo"] = photo or ""
            break
    else:
        saved.append({"key": skey, "name": "", "photo": photo or ""})
    write_csv(mcsv, ["key", "name", "photo"], [[m["key"], m.get("name", ""), m["photo"]] for m in saved])


def save_fix(data_dir, row, before):
    """Keep what staff fixed in the «تعديل» dialog after the program closes: changed fields ->
    corrections.xlsx, uploaded photo -> manual_photos/<key>.<ext>, zip photo -> matches.csv (an older
    manual photo of this student is moved to manual_photos/old, not deleted). Updates row in place."""
    key = str(row["key"]).strip().lower()
    changes = {FIELDS.index(k): (label, row.get(k) or "") for k, label in FIX_COLS.items()
               if str(row.get(k) or "").strip() != str(before.get(k) or "").strip()}
    if changes:
        _set_corrections(os.path.join(data_dir, "corrections.xlsx"), key, changes)
    manual = os.path.join(data_dir, "manual_photos")
    os.makedirs(manual, exist_ok=True)
    old_mp = _manual_file(manual, key, str(row.get("email") or "").strip().lower())
    if row.get("photo_bytes"):
        try:
            ext = "." + (Image.open(io.BytesIO(row["photo_bytes"])).format or "jpeg").lower()
        except Exception:
            ext = ".jpg"
        ext = ".jpg" if ext == ".jpeg" else ext
        safe = re.sub(r'[<>:"/\\|?*]', "_", key)
        path = os.path.join(manual, safe + ext)
        if old_mp and os.path.normcase(old_mp) != os.path.normcase(path):
            _put_aside(old_mp)
        with open(path, "wb") as fh:
            fh.write(row["photo_bytes"])
        row.update(manual_photo=path, photo_bytes=None, photo=None)
    elif row.get("photo") and not row.get("manual_photo"):
        if old_mp:
            _put_aside(old_mp)
        if row.get("skey"):
            _set_match(os.path.join(data_dir, "output"), row["skey"], row["photo"])


def _put_aside(path):
    old = os.path.join(os.path.dirname(path), "old")
    os.makedirs(old, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem, ext = os.path.splitext(os.path.basename(path))
    os.replace(path, os.path.join(old, f"{stem}_{stamp}{ext}"))


def recheck(row):
    """problems [Arabic] of one row after the user edited it (data + chosen photo)"""
    data, _ = _photo_data(row, {})
    img, why = check_photo(data)
    if img is not None and row.get("photo_ok"):
        why = []   # accepted as it is
    return check_data(_tup(row)) + why


def _photo_data(row, zips):
    """(bytes or None, label): uploaded photo, then manual_photos file, then the chosen zip photo"""
    if row.get("photo_bytes"):
        return row["photo_bytes"], "upload:" + __import__("hashlib").md5(row["photo_bytes"]).hexdigest()[:8]
    mp = row.get("manual_photo")
    if mp and os.path.exists(mp):
        with open(mp, "rb") as fh:
            return fh.read(), f"manual:{os.path.basename(mp)}:{os.path.getmtime(mp):.0f}"
    n = row.get("photo")
    if n and row.get("zip"):
        if row["zip"] not in zips:
            zips[row["zip"]] = zipfile.ZipFile(row["zip"])
        return zips[row["zip"]].read(n), n
    return None, ""


def _img(x):
    return x.convert("RGB") if isinstance(x, Image.Image) else Image.open(x).convert("RGB")


def render(rows, issue, issue1, expiry, data_dir, out_dir, front, back, only_new=False):
    """Make the cards of `rows` (dicts from load(), maybe edited: fields, photo, photo_bytes).
    Rows that still have problems are listed in report.xlsx, not drawn. only_new=True (CLI) skips
    students whose card is already made with the same data. front/back = PIL image or file path.
    Returns dict(pdf, report, new_dir, made, already, failed, problems)."""
    front, back = _img(front), _img(back)
    cards_dir = os.path.join(out_dir, "cards")
    os.makedirs(cards_dir, exist_ok=True)
    report = os.path.join(out_dir, "report.xlsx")
    issued = read_issued(report, os.path.join(out_dir, "issued.csv"))
    issue1 = issue1 or issue
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    new_dir = os.path.join(out_dir, f"new_{stamp}")
    new_cards, new_rows, problems, already = [], [], [], 0
    zips = {}
    try:
        for row in rows:
            r, sid = _tup(row), row["key"]
            old = issued.get(sid)
            data, plabel = _photo_data(row, zips)
            iss = issue1 if is_first_stage(r[7]) else issue
            sig = __import__("hashlib").md5(repr([r[1], r[2], fmt_date(r[3]), r[4], r[5], r[6], r[7],
                                                  plabel, iss, expiry]).encode()).hexdigest()[:12]
            if only_new and old:
                have = old.get("card") and os.path.exists(os.path.join(cards_dir, old["card"]))
                if have and old.get("sig") == sig:
                    already += 1  # same data as the card already made
                    continue
                if have and not old.get("sig") and old.get("submitted") == f"{r[0]:%Y-%m-%d %H:%M:%S}":
                    old["sig"] = sig  # card from an older version of this tool, nothing changed
                    already += 1
                    continue
            img, why = check_photo(data)
            if img is not None and row.get("photo_ok"):
                why = []   # «قبول الصورة كما هي»: user accepted the photo despite the checks
            why = check_data(r) + why
            if why:
                note = " (لديه هوية سابقة)" if old else ""
                problems.append((row.get("row"), r[1], r[8], r[9], "؛ ".join(why) + note,
                                 "\n".join(os.path.basename(n) for n in row.get("suggested", []))
                                 if "لم يتم العثور" in why[-1] else ""))
                continue
            card = front.copy()
            d = ImageDraw.Draw(card)
            vals = [(r[1], True), (r[2], False), (fmt_date(r[3]), False),
                    ((r[6] or "").strip(), True), (iss, False), (expiry, False)]
            for box, (v, is_ar) in zip(BOXES, vals):
                draw_in(d, box, v, is_ar)
            draw_in(d, DEPT_BOX, (r[4] or "").strip(), True, fill="white", size=36)
            draw_in(d, TYPE_BOX, (r[5] or "").strip(), True, fill="white", size=36)
            stage = str(r[7] or "").strip()
            if stage:
                stage = stage if "المرحلة" in stage else f"المرحلة {stage}"
                draw_in(d, STAGE_BOX, stage, True, fill=STAGE_COLOR, size=32, align="center")
            card.paste(cover(img, PHOTO[2] - PHOTO[0], PHOTO[3] - PHOTO[1]), PHOTO[:2])
            safe = "".join(c for c in r[2] if c.isalnum() or c == " ").strip() or f"row{row.get('row')}"
            fname = f"{safe} - {sid.split('@')[0]}.png"
            if old and old.get("card") and old["card"] != fname and \
                    os.path.exists(os.path.join(cards_dir, old["card"])):
                os.remove(os.path.join(cards_dir, old["card"]))  # replaced by the newer data
            card.save(os.path.join(cards_dir, fname))
            os.makedirs(new_dir, exist_ok=True)
            card.save(os.path.join(new_dir, fname))
            new_cards.append(card)
            new_rows.append((r[1], r[8], r[7], "تحديث" if old else "جديد", fname))
            issued[sid] = {"email": sid, "name": r[1], "name_en": r[2], "phone": r[9],
                           "stage": r[7], "dept": r[4], "type": r[5],
                           "submitted": f"{r[0]:%Y-%m-%d %H:%M:%S}", "sig": sig,
                           "card": fname, "made": stamp, "photo": plabel}
    finally:
        for z in zips.values():
            z.close()

    pdf = None
    if new_cards:
        pdf = os.path.join(new_dir, "cards_print.pdf")
        make_pdf(new_cards, back, pdf)
    write_report(report, issued, problems, new_rows)
    for f in ("issued.csv", "problems.xlsx"):  # replaced by report.xlsx
        if os.path.exists(os.path.join(out_dir, f)):
            os.replace(os.path.join(out_dir, f), os.path.join(out_dir, f + ".old"))
    if not only_new:  # keep the photo choices made in the UI for the next load()
        mcsv = os.path.join(out_dir, "matches.csv")
        chosen = {row["skey"]: row["photo"] for row in rows if row.get("skey") and row.get("photo")}
        saved = read_csv(mcsv)
        if saved and chosen:
            for m in saved:
                if m.get("key") in chosen:
                    m["photo"] = chosen[m["key"]]
            write_csv(mcsv, ["key", "name", "photo"], [[m["key"], m["name"], m["photo"]] for m in saved])
    return dict(pdf=pdf, report=report, new_dir=new_dir if new_cards else None,
                made=len(new_cards), already=already, failed=len(problems), problems=problems)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DATA, help="folder with front/back, corrections, output")
    ap.add_argument("--xlsx", default="", help="form responses .xlsx (default: newest in --data)")
    ap.add_argument("--zip", default="", help="photos .zip (default: the zip with most images)")
    ap.add_argument("--issue", default="", help="issue date text, e.g. 23/11/2026")
    ap.add_argument("--issue1", default="", help="issue date for first-stage students")
    ap.add_argument("--expiry", default="", help="expiry date text")
    a = ap.parse_args()

    def n_images(z):  # the photos zip is the one with the most images
        try:
            return sum(1 for n in zipfile.ZipFile(z).namelist() if n.lower().endswith(IMG_EXT))
        except zipfile.BadZipFile:
            return -1
    if not a.xlsx:
        a.xlsx = pick("اختر ملف الإكسل (أسماء الطلبة)", ("Excel", "*.xlsx"), a.data, "") \
            or newest(a.data, "*.xlsx")
    if not a.zip:
        zips = glob.glob(os.path.join(a.data, "*.zip"))
        a.zip = pick("اختر ملف الصور (zip)", ("Zip", "*.zip"), a.data, "") \
            or (max(zips, key=n_images) if zips else "")
    if not a.zip:
        sys.exit("لم يتم العثور على ملف الصور zip")
    if not a.issue:
        a.issue = input("Issue date (e.g. 20/09/2026): ").strip()
    if not a.issue1:
        a.issue1 = input("Issue date for FIRST stage (Enter = same): ").strip() or a.issue
    if not a.expiry:
        a.expiry = input("Expiry date (e.g. 01/10/2027): ").strip()

    front = Image.open(newest(a.data, "front.*")).convert("RGB")
    back = Image.open(newest(a.data, "back.*")).convert("RGB")
    print("sheet :", os.path.basename(a.xlsx))
    print("photos:", os.path.basename(a.zip))
    stats = {}
    rows = load(a.xlsx, a.zip, a.data, check_photos=False, stats=stats)
    res = render(rows, a.issue, a.issue1, a.expiry, a.data, os.path.join(a.data, "output"),
                 front, back, only_new=True)
    print(f"new/updated cards: {res['made']}  unchanged: {res['already']}  failed: {res['failed']}"
          f"  duplicates dropped: {stats['dups']}")
    print("report:", res["report"])
    if res["pdf"]:
        print("print this:", res["pdf"])


def make_pdf(cards, back, path, dpi=300):
    mm = dpi / 25.4
    pw, ph = int(210 * mm), int(297 * mm)
    cw, ch = int(85.6 * mm), int(54 * mm)
    gx, gy = int(6 * mm), int(6 * mm)
    x0 = (pw - 2 * cw - gx) // 2
    y0 = (ph - 4 * ch - 3 * gy) // 2
    bk = back.resize((cw, ch), Image.LANCZOS)
    pages = []
    for s in range(0, len(cards), 8):
        fp = Image.new("RGB", (pw, ph), "white")
        bp = Image.new("RGB", (pw, ph), "white")
        for k, c in enumerate(cards[s:s + 8]):
            col, row = k % 2, k // 2
            y = y0 + row * (ch + gy)
            fp.paste(c.resize((cw, ch), Image.LANCZOS), (x0 + col * (cw + gx), y))
            bp.paste(bk, (x0 + (1 - col) * (cw + gx), y))  # mirrored for duplex
        pages += [fp, bp]
    pages[0].save(path, save_all=True, append_images=pages[1:], resolution=dpi)


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            print(e.code)
    except PermissionError as e:
        print("ERROR: close this file (open in Excel/PDF viewer) and run again:", e.filename)
    except Exception as e:  # show the error instead of closing the window
        print("ERROR:", e)
    if FROZEN:
        input("Press Enter to close...")
