Next session (written 2026-12-15, DEV laptop)
Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: 2.6.9 BUILT 2026-12-15 (dist\release\2.6.9, release commit 173e886). SERVER still on 2.6.6
  (offline today; 2.6.8 never installed). 2.6.9 contains everything of 2.6.8 plus:
- upload no longer resent after 401 (server-update hang at «0.0 من 137.6 MB»);
- role rights count on archive/rankings/notes; per-user editor uses the assigned role;
  backup/restore need an admin token; templates need settings:templates; /sync checks each write;
- «مسح ورفع» in the archive dialog (not tried with the Canon MF270 yet);
- registration_web «تصدير» = ID card form columns.

Next:
1. SERVER: FULL CertificateManagerUpdate-2.6.9 folder by USB, Update.bat as Administrator
   (backs up the DB, runs 0016, publishes the client update). Check a laptop is offered 2.6.9.
2. Then: staff made admin back to their roles; anyone with a wrong own-screen list: per-user editor,
   untick all screens, save. Sign in as one person per role and check screens and buttons.
3. After a few days of «ستُرفض» rows in «سجل النشاط»: permission_enforce=true.
4. Scanner eye-check (الزجاج + المغذّي); «تعديل» restart check in student IDs (backup taken:
   F:\CR_PY\db_backups_dev\student_ids_2026-12-15).
5. Student Affairs split: plan in docs/plans/split_student_affairs.md (another session) - review it.
Build: stash only data/roles_config.json + data/user_roles.json, build, pop.
Rule from user (2026-12-14): ask before anything near a CLAUDE.md rule (secrets, DB writes, downloads).
