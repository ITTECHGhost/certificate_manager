# Final plan — College archive + student affairs merged into the program (2026-12-01)
Agreed by: project manager, software engineer, UI/UX designer; execution by the AI-agent expert.

## Decisions everyone agreed on
- **Archive covers everything**: issued certificates, incoming/outgoing letters, graduation orders, ranking lists, student files.
- **Add, don't rewrite**: the 3 file tables that work today (order images 0005, ranking images 0012, issued documents 0013) stay. New tables for the new kinds + one read-only view `v_archive_all` gives one search over all of them.
- **Units first**: nothing new is exposed before the server checks the user's unit from the login token (no more trusting the laptop's `personnel_id`).
- **Merge = move the data, not the Django look**: student-affairs data goes into MySQL and new screens in the program; Django becomes read-only, then retired.
- **New screens are online-only** (show "needs connection" offline). Offline certificate printing is unchanged.

## Data (migrations; you run each on the dev DB after a backup, then the server)
- **0016** `units`, `personnel_units`, `archive_documents` (incoming/outgoing/student_file/other: number, date, subject, party, unit, student), `archive_files` (sha256 file, versions by `supersedes_id`, soft delete), view `v_archive_all`.
- **0017** `reg_applicants`, `reg_holds`, `reg_requests`, `reg_request_steps` (append-only history), `reg_import_map`.
- One-off `scripts/import_registration.py`: reads the Django SQLite read-only, dry-run report first (matched / new / conflict), re-runnable, checks every file's hash, never deletes the source.

## Screens (first release = 4 screens)
1. **Archive search**: one search box + filter chips (type, year, unit), list on the right, preview on the left.
2. **Upload / scan** in 3 steps (source → details → review & save) + document page with versions.
3. **Student file → «الوثائق» tab** (reuse the student profile).
4. **Unit inbox**: tabs (عندي / أرسلتها / المنتهية / المرفوضة), request steps student affairs → finance → legal, approve / reject with reason, holds list.
Sidebar regrouped: الرئيسية / شؤون الطلبة / الأرشيف / التقارير / الملاحظات / الإعدادات.
Postponed: letters workflow timeline, ID-card printing, rejected list extras, roster export, OCR, dashboard stats.

## How it is built with Claude Code (33 tickets: 25 Haiku = 76%)
- A strong model writes each ticket in `docs/tickets/NNN-*.md` (allowed files, function signatures, a pattern file to copy, tests already written and failing, "done when"). For hard parts it writes the skeleton + tests; Haiku fills the bodies.
- Haiku runs one ticket per subagent. It may only touch the files listed; it never edits tests, never runs SQL, never commits or pushes.
- The strong model reviews every diff, runs `py -3 -m pytest -q`, and commits. You OK the push once per wave.
- Two tickets that run at the same time never share a file. After 2 failed Haiku tries a ticket goes to Sonnet.
- Honest note: by effort Haiku does about 60% (the strong-model tickets are the harder ones).

| Wave | Work | Gate (you) |
|---|---|---|
| W0 | Units + `require_unit` check; shared file store (`archive_store.py`) | OK the ticket batch |
| W1 | Archive tables, view, rollbacks; 3 old routers switched to the unit check | Run 0016 on dev DB |
| W2 | Archive routes: upload, search, open/download, soft delete, replace, all-archive search; repositories | OK push |
| W3 | Student-affairs tables, rules (holds, send/accept/reject), import script design | Run 0017 on dev DB |
| W4 | Holds/requests/steps routes, repositories, import script filled | Dry-run import on a COPY; OK real import |
| W5 | The 4 screens + sidebar | Click-through on a dev laptop, offline check |
| W6 | Cutover: Django read-only, docs | OK; release only when you ask |

## Decisions needed from you
1. The list of units and who is in each (blocks W0).
2. Before acceptance, are applicants separate from the main students table? (Recommended: yes, until accepted.)
3. Student matching key for the import (national ID? + mother's name) and who resolves conflicts.
4. Letters: visible to the owning unit only, or college-wide?
5. Who may soft-delete / restore archive documents (admin only?).
6. Cutover: a fixed date to stop Django, or read-only in parallel for a while?
7. Server disk: backup folder and space for scans.
