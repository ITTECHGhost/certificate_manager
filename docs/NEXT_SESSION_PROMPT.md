Next session (written 2026-12-14, DEV laptop)
Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: 2.6.8 BUILT 2026-12-14 (dist\release\2.6.8), not yet on the SERVER. It has the user activity log,
  the sign-out fix and the server-update Python lookup.
- Migration 0016 user_activity: run on DEV DB 2026-12-14 (backup in F:\CR_PY\db_backups_dev).
  NOT run on the SERVER yet.
- Checked on DEV against the DB: login_failed, login, session_expired, action (PUT /settings),
  «سجل النشاط» tab, Excel export (RTL, same rows), logout.
- Fixed 2026-12-14: api_client.clear_login() now POSTs /api/logout (before: no logout row, token
  stayed valid 12 h). 3 new tests in tests/test_login_token.py; full suite passes.
- Not fixed: «انتهاء الجلسة» rows show the IP of the login that swept them, not the old PC.
- AppServ mysqldump/mysql need --no-defaults (my.ini "no-beep").

Next:
0. (2026-12-14, cloud, NOT eye-checked) Archive dialog «أرشيف الوثيقة» has «مسح ورفع»: scanner select +
   الزجاج/المغذّي, scans 300 dpi A4 PDF (services/scanner.py) and uploads it like a chosen file
   (same number check, one transaction). Test on DEV with the Canon MF270 (glass + feeder).
1. SERVER: copy the FULL CertificateManagerUpdate-2.6.8 folder by USB, Update.bat as Administrator,
   check «Client update ... published», mysqldump + run 0016, then a laptop offers 2.6.8.
   In-app server upload is tested only with the next small update (2.6.9).
   ID cards (2026-12-14, DEV, not in 2.6.8): «تعديل» now saves fixes to disk (corrections.xlsx,
   manual_photos, matches.csv); «الجديدة والمعدّلة فقط» checkbox (on). Tests only, not eye-checked.
   User to paste tools/student_ids/rename_form_photos.gs into the Google Form (photos named by email).
2. After a few days: filter «ستُرفض عند تفعيل الصلاحيات», fix roles, then permission_enforce=true.
SERVER still on 2.6.3 until it gets 2.6.7/2.6.8 (see releases.md).
Build: stash only tracked user edits (data/roles_config.json, data/user_roles.json), build, pop.
Rule from user (2026-12-14): ask before anything near a CLAUDE.md rule (secrets, DB writes, downloads).
