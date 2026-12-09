Next session (written 2026-12-09, DEV laptop)
Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: 2.6.7 released. After it (not built yet): user activity log.
- Migration 0016 user_activity (+ sql/fixes/rollback_0016). NOT run anywhere yet: dev DB first
  (mysqldump to F:\CR_PY\db_backups_dev), then the server.
- Server: certificate_manager_api/activity_log.py; logs login / login_failed / logout / session_expired,
  every write (user, PC name, version, route, sp names, HTTP result), refused and audit_refused.
- Reads of page data now checked against «:view» keys (permission_guard.required_for_read), log only;
  separate switch "permission_enforce_reads" in app_keys.json.
- Client sends X-Client-Host + X-App-Version (api_client). Settings > «سجل النشاط» (admin only):
  search, event, dates, pages, Excel export. Not tried on screen yet.
- Tests: py -3 -m pytest -q → 771 passed.

Next:
1. Run 0016 on dev, open the client, sign in/out, save something, check the tab and the Excel.
2. Build 2.6.8 (ask first), update SERVER (Update.bat), run 0016 there.
3. After a few days: filter «ستُرفض عند تفعيل الصلاحيات», fix roles, then permission_enforce=true.
SERVER still on 2.6.3 until it gets 2.6.7/2.6.8 (see releases.md).
Build: stash only tracked user edits (data/roles_config.json, data/user_roles.json), build, pop.
