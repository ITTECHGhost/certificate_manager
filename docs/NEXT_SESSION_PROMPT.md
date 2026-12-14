Next session (written 2026-12-14, DEV laptop)
Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: 2.6.7 released. Since then (not built yet): user activity log + sign-out fix.
- Migration 0016 user_activity: run on DEV DB 2026-12-14 (backup in F:\CR_PY\db_backups_dev).
  NOT run on the SERVER yet.
- Checked on DEV against the DB: login_failed, login, session_expired, action (PUT /settings),
  «سجل النشاط» tab, Excel export (RTL, same rows), logout.
- Fixed 2026-12-14: api_client.clear_login() now POSTs /api/logout (before: no logout row, token
  stayed valid 12 h). 3 new tests in tests/test_login_token.py; full suite passes.
- Not fixed: «انتهاء الجلسة» rows show the IP of the login that swept them, not the old PC.
- AppServ mysqldump/mysql need --no-defaults (my.ini "no-beep").

Next:
1. Build 2.6.8 (ask first), update SERVER (Update.bat), mysqldump + run 0016 there.
2. After a few days: filter «ستُرفض عند تفعيل الصلاحيات», fix roles, then permission_enforce=true.
SERVER still on 2.6.3 until it gets 2.6.7/2.6.8 (see releases.md).
Build: stash only tracked user edits (data/roles_config.json, data/user_roles.json), build, pop.
Rule from user (2026-12-14): ask before anything near a CLAUDE.md rule (secrets, DB writes, downloads).
