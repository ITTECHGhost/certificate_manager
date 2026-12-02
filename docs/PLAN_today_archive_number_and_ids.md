# Today (2026-12-02): A. issue number at archiving  ·  B. student ID card page
16 tickets: 13 Haiku (81%), 3 Sonnet. Each ticket = its own session, then that session is cleared.

## Decisions (user, 2026-12-02)
- A certificate is PRINTED WITHOUT a number. Staff sign, stamp and WRITE the number by hand.
- On the archive page they TYPE that handwritten number and upload the scan. Server saves number + scan +
  archive date in ONE transaction; the record is then locked. Old records keep their numbers.
- ID cards: a page in the program (xlsx + photos zip → mapping table with photo per student, fix
  data or choose another photo → print PDF). Runs on the laptop only. Add `arabic_reshaper` + `python-bidi`.

## Rules for EVERY ticket session
Read CLAUDE.md, `.ai/rules.md` and the ticket only. Edit ONLY the files listed. Do not edit tests you
did not write in this ticket; never run SQL, never commit, push, pip install (except B2), delete files,
or touch `templets/`, `docs/TODO.md`, `local_cache.db`. Done = the listed test command passes; report:
changed files, test line, anything unclear. Stop and report if another file is needed.

## A. Issue number at archiving
**A1 (Sonnet)** server `certificate_manager_api/routers/issued_doc_files.py` + new `tests/test_archive_number.py`.
POST `/{cert_id}` takes optional form field `certificate_number`. For kind=signed on a record WITHOUT a
number: required (400 «اكتب رقم الوثيقة المكتوب باليد»), trimmed, same format as today's numbers
(see `routers/issued_certificates.py` `_max_issued_number`, e.g. `420/44`), must not belong to another
issued_certificates row of the same year (409 «الرقم مستعمل للوثيقة …»); UPDATE the number in the SAME
transaction as the file row (file .part→rename only after commit, as now). Record that already has a
number: field ignored. Tests: missing number 400; duplicate 409; success sets number; failure leaves
no number and no file row. Command: `py -3 -m pytest -q tests/test_archive_number.py tests/test_all_or_nothing.py`.

**A2 (Haiku)** `services/issued_doc_files.py` `upload(...)` gets `certificate_number: str | None = None`,
sent as form field. Test in `tests/test_issued_doc_files_client.py` (new): the field is sent.

**A3 (Haiku, after A2)** `nicegui_screens/issued_certificates_screen.py` `_show_archive`: when the row has
no `certificate_number`, show `UI.text_input("رقم الوثيقة المكتوب باليد", placeholder="مثال: 420/44")`
above the upload; upload refused in the client while empty; pass it to `idf.upload`; after success the
dialog title and the list show the number (call the screen's existing refresh). Server error text shown as is.

**A4 (Haiku)** `nicegui_screens/certificate_screen.py`: remove the «رقم الوثيقة» input and its
«الرقم التالي» button (around lines 214–227); every place that reads `self.cert_number_input` gets `""`/None
(lines ~542, 855, 960, 1174) so the record is saved with `certificate_number=None` and the template gets
an empty number. Keep everything else. Test: `py -3 -m pytest -q tests -k certificate`.

**A5 (Haiku, after A3)** same screen file as A3: in «المسودات المطبوعة» rows show «بلا رقم» when empty;
archive button label «أرشفة (رقم + نسخة موقعة)».

**A6 (Haiku)** `data/repositories/certificates.py`: confirm insert/update (online and offline queue) work
with `certificate_number=None`; add `tests/test_print_without_number.py` (offline insert with None queues
fine, online insert sends null). Fix only if the test fails.

**A7 (Haiku, last)** `.ai/bug-ledger.md` one dated entry (what changed, DEV laptop, old numbered records kept).

## B. Student ID card page
**B1 (Sonnet)** `tools/student_ids/make_ids.py` → importable without changing the CLI result. Add:
`load(xlsx_path, zip_path, data_dir) -> list[dict]` (one dict per student: fields, `photo` = matched zip
name or None, `score`, `problems` [Arabic]), `photo_names(zip_path) -> list[str]`,
`thumbnail(zip_path, name, size=160) -> bytes` (JPEG),
`render(rows, issue, issue1, expiry, data_dir, out_dir, front, back) -> dict(pdf=..., report=...)`
using row edits and chosen photos. `main()` calls these. Test `tests/test_make_ids_lib.py` builds a tiny
synthetic xlsx + zip + front/back in tmp_path (NO real data): load matches, problems for a bad row,
render makes a PDF.

**B2 (Haiku)** add `arabic_reshaper` and `python-bidi` to `requirements.txt` with the versions installed
by `py -3 -m pip show`; if not installed, install them (only this ticket may pip install). Check the
PyInstaller spec/build (grep `hiddenimports` in `scripts/`/`*.spec`) includes them; add if needed.

**B3–B6 (Haiku, one after another, file `nicegui_screens/student_ids_screen.py`, new)**
- B3: page «هويات الطلبة»: pick xlsx, zip, front image, back image (remembered under the app data folder),
  issue date, first-stage issue date, expiry. «قراءة الملفات» → `run.io_bound(load, …)`.
- B4: mapping table (paginated 25): thumbnail, name, stage/department, ID fields, problems in red;
  filter «المشاكل فقط»; counts «سليم N / مشاكل N».
- B5: row dialog: edit fields; «اختيار صورة أخرى» = grid of zip thumbnails (search by file name) or upload
  a photo; saving clears that row's problems if fixed.
- B6: «إنشاء البطاقات» → `run.io_bound(render, …)` → `deliver_file` PDF (+ report.xlsx). Busy state while
  running; errors in Arabic.
Pure helpers (filters, counts) in the same file; test `tests/test_student_ids_screen.py` (B6 writes it).

**B7 (Haiku)** menu + permission: `nicegui_ui/ui_theme.py` NAV_ITEMS `{"key":"student_ids","ar":"هويات الطلبة","icon":"badge"}`,
`nicegui_screens/dashboard_screen.py` screen branch + header title + allowed key (same as «feedback»).
Visible to everyone for now.

## Order (waves) — files never overlap inside a wave
| Wave | Parallel tickets |
|---|---|
| 1 | A1 (Sonnet), B1 (Sonnet), A4, A6, B2, B7 (Haiku) |
| 2 | A2 → A3 → A5 (one after another); B3 → B4 → B5 → B6 (one after another) |
| 3 | A7 (Haiku); **Review (Sonnet)**: diff vs tickets, full `py -3 -m pytest -q -p no:warnings`, fix small issues, one commit per part (A, B) with detailed messages. No push. |
Then the user: test print-without-number + archive with number on the local server; run the ID page on
a copy of the real sheet; OK push and release 2.6.3.

## Run prompt (paste into this session to start)
> Run docs/PLAN_today_archive_number_and_ids.md. For each ticket start a fresh session
> (`use_worktree: false`, model `claude-haiku-5-5` for Haiku tickets, `claude-sonnet-5-5` for Sonnet ones)
> whose brief is: "Do ticket <ID> of docs/PLAN_today_archive_number_and_ids.md. Follow the rules section."
> Run a wave's tickets in parallel, the next wave only when all are done. Check each report against the
> ticket; failed twice on Haiku → rerun on Sonnet. Clear/archive each session when it is done. After
> wave 3 tell me what to test. No push, no release without my OK.
