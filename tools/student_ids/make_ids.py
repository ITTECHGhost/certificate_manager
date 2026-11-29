"""Make temporary student ID cards from the Google-Form sheet + Drive photos zip.

Data lives OUTSIDE the repo (real student data): F:\\CR_PY\\student_ids_data
  *.xlsx  form responses   *.zip  Drive photos   front.*  back.*  card images
Usage:
  py -3 tools\\student_ids\\make_ids.py --issue 23/11/2026 --expiry 30/09/2027
Each run makes cards only for NEW students or students who sent the form again
(issued.csv remembers who got a card from which submission; delete it to redo all).
Output in <data>\\output: new_<date>\\ (this run's cards + cards_print.pdf, A4,
8 per page, fronts then mirrored backs for duplex), cards\\ (everyone's latest card),
matches.csv (submission -> photo, editable), problems.xlsx (Arabic reasons +
suggested photos). Fixes without resubmitting: corrections.xlsx (email | column |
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


_TR = str.maketrans("أإآةىؤئ", "اااهيوي")


def norm(s):
    return "".join(c for c in str(s or "").lower().translate(_TR) if c.isalpha())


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


def match_photos(rows, zf):
    """Drive zip times are upload times in another zone (whole-hour offset),
    a few seconds to minutes before the form timestamp. Pick the offset that
    matches most rows, then the closest earlier unused photo for each row."""
    infos = [i for i in zf.infolist() if not i.is_dir()]
    times = [(datetime(*i.date_time), i.filename) for i in infos]
    best = None
    for h in range(-14, 15):
        pairs = []
        for idx, r in enumerate(rows):
            t = r[0] - timedelta(hours=h)
            for zt, n in times:
                sec = (t - zt).total_seconds()
                if -5 <= sec <= 900:
                    s = sim((r[1], r[2]), uploader_of(n))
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
            s = sim((r[1], r[2]), uploader_of(n))
            if s >= 0.85:
                cands.append((s, n))
        if cands:
            n = max(cands)[1]
            best[idx] = n
            used.add(n)
    return best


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
        h = str(r[1]).strip().lower()
        n = next((n for n, keys in enumerate(COLS) if any(k in h or h in k for k in keys)), None)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=DATA)
    ap.add_argument("--issue", default="", help="issue date text, e.g. 23/11/2026")
    ap.add_argument("--expiry", default="", help="expiry date text")
    a = ap.parse_args()
    if not a.issue:
        a.issue = input("Issue date (e.g. 20/09/2026): ").strip()
    if not a.expiry:
        a.expiry = input("Expiry date (e.g. 01/10/2027): ").strip()

    xlsx = newest(a.data, "*.xlsx")
    newest(a.data, "*.zip")  # exits with a message if there is no zip

    def n_images(z):  # the photos zip is the one with the most images
        try:
            return sum(1 for n in zipfile.ZipFile(z).namelist()
                       if n.lower().endswith((".jpg", ".jpeg", ".png", ".heic", ".webp")))
        except zipfile.BadZipFile:
            return -1
    zpath = max(glob.glob(os.path.join(a.data, "*.zip")), key=n_images)
    front = Image.open(newest(a.data, "front.*")).convert("RGB")
    back = Image.open(newest(a.data, "back.*")).convert("RGB")
    print("sheet :", os.path.basename(xlsx))
    print("photos:", os.path.basename(zpath))
    out = os.path.join(a.data, "output")
    os.makedirs(os.path.join(out, "cards"), exist_ok=True)
    manual = os.path.join(a.data, "manual_photos")
    os.makedirs(manual, exist_ok=True)

    ws = openpyxl.load_workbook(xlsx).active
    cols = find_cols(next(ws.iter_rows(max_row=1, values_only=True)))
    if cols[8] is None:
        print("  ! no 'Email address' column - duplicates checked by Arabic name")
    rows = [[r[c] if c is not None else None for c in cols]
            for r in ws.iter_rows(min_row=2, values_only=True)]
    rows = [r for r in rows if r[0] and r[1]]
    zf = zipfile.ZipFile(zpath)
    znames = set(zf.namelist())

    def key(r):  # one student = one email (or Arabic name in old sheets)
        return str(r[8] or "").strip().lower() or " ".join(str(r[1]).split())

    def skey(r):  # one submission = student + form timestamp
        return f"{key(r)}|{r[0]:%Y-%m-%d %H:%M:%S}"

    # corrections typed by staff (applied to the student's rows) + automatic name fixes
    for em, n, val in read_corrections(os.path.join(a.data, "corrections.xlsx")):
        for r in rows:
            if key(r) == em:
                r[n] = val
    for r in rows:
        clean_names(r)

    # photo matches: saved by submission (email + time); edited/kept ones win, new rows matched
    mcsv = os.path.join(out, "matches.csv")
    saved = {m["key"]: m["photo"] for m in read_csv(mcsv) if m.get("key") and m.get("photo") in znames}
    auto = match_photos(rows, zf)
    matches = {i: saved.get(skey(r)) or auto.get(i, "") for i, r in enumerate(rows)}
    write_csv(mcsv, ["key", "name", "photo"],
              [[skey(r), r[1], matches[i]] for i, r in enumerate(rows)])
    used = set(matches.values())

    def photo_bytes(r, i):
        for f in glob.glob(os.path.join(manual, "*")):  # manual_photos\<email>.jpg wins
            if os.path.splitext(os.path.basename(f))[0].strip().lower() == key(r):
                with open(f, "rb") as fh:
                    return fh.read()
        if matches[i]:
            return zf.read(matches[i])
        # sent the form again without a new photo -> use the photo of an earlier submission
        prev = [matches[j] for j, x in enumerate(rows) if key(x) == key(r) and matches[j]]
        return zf.read(prev[-1]) if prev else None

    def candidates(r):
        first = norm(str(r[1]).split()[0]) if str(r[1]).split() else ""

        def score(n):  # name likeness; same first name counts (photo sent from a relative's account)
            s = sim((r[1], r[2]), uploader_of(n))
            up = uploader_of(n).split()
            return max(s, 0.6) if up and first and norm(up[0]) == first else s
        sc = sorted(((score(n), n) for n in znames
                     if n not in used and not n.endswith("/")), reverse=True)
        return "\n".join(os.path.basename(n) for s, n in sc[:3] if s >= 0.4)

    # duplicates: same email -> keep the latest submission
    latest = {}
    for i, r in enumerate(rows):
        if key(r) not in latest or r[0] >= rows[latest[key(r)]][0]:
            latest[key(r)] = i

    # issued.csv: who already has a card, made from which submission
    icsv = os.path.join(out, "issued.csv")
    issued = {x["email"]: x for x in read_csv(icsv)}
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    new_dir = os.path.join(out, f"new_{stamp}")

    new_cards, problems, dups, already = [], [], 0, 0
    for i, r in enumerate(rows):
        name_ar, name_en = r[1], r[2]
        if latest[key(r)] != i:
            dups += 1
            continue
        old = issued.get(key(r))
        if old and old["submitted"] == f"{r[0]:%Y-%m-%d %H:%M:%S}" and \
                os.path.exists(os.path.join(out, "cards", old["card"])):
            already += 1
            continue
        img, why = check_photo(photo_bytes(r, i))
        why = check_data(r) + why
        if why:
            note = " (لديه هوية سابقة)" if old else ""
            problems.append((i + 2, name_ar, r[8], r[9], "؛ ".join(why) + note,
                             candidates(r) if "لم يتم العثور" in why[-1] else ""))
            continue
        card = front.copy()
        d = ImageDraw.Draw(card)
        vals = [(name_ar, True), (name_en, False), (fmt_date(r[3]), False),
                ((r[6] or "").strip(), True), (a.issue, False), (a.expiry, False)]
        for box, (v, is_ar) in zip(BOXES, vals):
            draw_in(d, box, v, is_ar)
        draw_in(d, DEPT_BOX, (r[4] or "").strip(), True, fill="white", size=36)
        draw_in(d, TYPE_BOX, (r[5] or "").strip(), True, fill="white", size=36)
        card.paste(cover(img, PHOTO[2] - PHOTO[0], PHOTO[3] - PHOTO[1]), PHOTO[:2])
        safe = "".join(c for c in name_en if c.isalnum() or c == " ").strip() or f"row{i + 2}"
        fname = f"{safe} - {key(r).split('@')[0]}.png"
        if old and old["card"] != fname and os.path.exists(os.path.join(out, "cards", old["card"])):
            os.remove(os.path.join(out, "cards", old["card"]))  # replaced by the newer submission
        card.save(os.path.join(out, "cards", fname))
        os.makedirs(new_dir, exist_ok=True)
        card.save(os.path.join(new_dir, fname))
        new_cards.append(card)
        issued[key(r)] = {"email": key(r), "submitted": f"{r[0]:%Y-%m-%d %H:%M:%S}",
                          "name": name_ar, "card": fname, "made": stamp}

    if new_cards:
        make_pdf(new_cards, back, os.path.join(new_dir, "cards_print.pdf"))
    write_csv(icsv, ["email", "submitted", "name", "card", "made"],
              [[x["email"], x["submitted"], x["name"], x["card"], x["made"]] for x in issued.values()])
    write_problems(problems, os.path.join(out, "problems.xlsx"))
    print(f"new cards: {len(new_cards)}  already issued: {already}  failed: {len(problems)}"
          f"  duplicates dropped: {dups}")
    if new_cards:
        print("print this:", os.path.join(new_dir, "cards_print.pdf"))


def write_problems(problems, path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "مشاكل"
    ws.sheet_view.rightToLeft = True
    ws.append(["الصف", "الاسم", "البريد الإلكتروني", "رقم الهاتف", "سبب الرفض", "صور مقترحة"])
    for p in problems:
        ws.append([str(v) if v is not None else "" for v in p])
    for col, w in zip("ABCDEF", (6, 30, 30, 16, 80, 60)):
        ws.column_dimensions[col].width = w
    wb.save(path)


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
