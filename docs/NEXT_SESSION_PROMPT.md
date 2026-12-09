# Next session (written 2026-12-09, DEV laptop)

Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: release 2.6.7 built (dist\release\2.6.7) and pushed (main 0452382). Server laptop is still on 2.6.3:
its update task (CertificateManagerServerUpdater) was not running, so the 2.6.6 upload waits uninstalled.

1. SERVER LAPTOP, FIRST: copy CertificateManagerUpdate-2.6.7 there, double-click Update.bat (no y/n now).
   Then Settings > Server update must show 2.6.7 and no «مهمة التحديث لا تعمل» warning.
2. From 2.6.7 the server repairs/starts its own update task (certificate_manager_api/updater_task.py:
   at start, after an upload «now», and from /status when stale; button «إصلاح وتشغيل المهمة»).
   Uploads report what the server received (upload_watch.py) and where they stopped.
3. Check on screen (not done): upload boxes keep the chosen file (thumbnail / zip icon, nicegui_ui/upload_utils.py
   + theme.css), the repair button, the «busy receiving» line during an upload.
4. English certificates: digits/brackets fixed (utils/docx_ltr.py, office_automation ArabicNumeral=2);
   print one on the server laptop after it gets 2.6.7 to confirm.
5. Templates: the user's current templets/ were committed with their OK on 2026-12-08 (5f0e548).
   Builds take templets/ from git; .deleted, new_temp and *_files are never shipped.
6. Later: permission_enforce on after the [perm audit] lines; evening postgrad certs issued before the fix (reprint?);
   rankings table photos (waiting on user); student affairs (registration_web) merge — plan first.

Build: stash only tracked user edits (docs/TODO.md, data/roles_config.json, data/user_roles.json), build, pop.
Tests: `py -3 -m pytest -q` (all pass at 2.6.7).
