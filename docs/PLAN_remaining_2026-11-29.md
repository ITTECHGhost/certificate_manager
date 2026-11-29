# What is left (2026-11-29) — test, release, then the remaining work

## A. Test (DEV laptop, before building 2.6.2)
Do it against the LOCAL dev server so the real server is not touched.
0. mysqldump the dev DB to `F:\CR_PY\db_backups_dev`, then run `sql/migrations/0015_user_sessions.sql` on it.
1. Start `certificate_manager_api\start_server.bat` (visible console). Start the client `py -3 main.py`.
2. Log in → the API console shows NO `[token audit]` line for your laptop.
3. Search students → results appear at once (local copy).
4. Stop the server console → within ~6 s the header says offline. Print a certificate →
   amber chip «1 بانتظار الرفع». Start the server again → the chip goes away; the print is on the server.
5. Change your own password → works. (Another user's password from a non-admin → only a log line now.)
6. Notes page (الملاحظات): send a note with «إرفاق سجل البرنامج» → it shows with the log.
Note: connecting the client to the local server syncs ITS templates into `templets/`. Commit or
back up your template work first, or point the client back to 172.50.1.100 right after.

## B. Release 2.6.2 and install on the server
1. Commit or stash your own edits (build refuses a dirty tree). `py -3 scripts\set_version.py 2.6.2`, commit `release: 2.6.2`.
2. `scripts\build_release.bat` → `dist\release\2.6.2\`.
3. SERVER laptop: mysqldump; run migrations not yet applied there (`migrate.py` lists them: 0010, 0012–0015 at least).
4. Copy `CertificateManagerUpdate-2.6.2` to the server, double-click `Update.bat`. API log shows `App keys … mode=audit`.
5. `publish_client_update.bat` → user laptops update. Keep `token_enforce=false` for a week.

## C. Remaining work, in order (one per session, each: plan → OK → tests → commit)
| # | Work | What it needs | Size |
|---|---|---|---|
| 1 | Turn on `token_enforce` | a week of API logs with no `[token audit]` from current laptops | tiny |
| 2 | Identity & units — migration 0008: `units`, `personnel_units`, `audit_log` (append only). Server reads the unit from the token; screens show by unit | 1 done; list of units and who is in each | large |
| 3 | Archive: finish — unit permissions on issued documents (after 2), nightly backup of `issue_archive\` + DB, monthly restore test | 2 done; backup disk/folder on the server | medium |
| 4 | Reading orders & ranking lists — test the review screen with your 4 images; choose the reading engine (cloud = images leave the college; local = needs a PC with 8 GB graphics card) | your decision on the engine | medium |
| 5 | Official rankings — run 0010, give `page:rankings` to the graduation unit, try a real Excel file | a real file | small |
| 6 | Student affairs web (registration_web) on the server — install, trial users, restore test; real form order, Excel columns, ID card fields | the paper samples, staff names | medium |
| 7 | Slow-call logs — compare laptops' logs (notes page) after 2.6.x is everywhere | logs from users | small |
| 8 | Update by changes only (small patch download) — try with a real build | — | small |
