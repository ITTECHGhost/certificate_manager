Next session (written 2026-12-15, DEV laptop)
Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: 2.6.9 BUILT 2026-12-15 (dist\release\2.6.9, release commit 173e886). SERVER still on 2.6.6
  (2.6.8 never installed). 2.6.9: no upload resend after 401, role rights on archive/rankings/notes,
  admin token for backup/restore, settings:templates, /sync checks each write, «مسح ورفع», regweb «تصدير».
Units split (after 2.6.9, NOT in any build; tests only, not eye-checked): docs/plans/split_student_affairs.md
  - sql/migrations/0017_units.sql (+ rollback): units, personnel_units (soft delete). NOT run on any DB.
  - routers/units.py: GET /units, GET/PUT /personnel/{id}/units (PUT enforced: admin or personnel:manage).
  - permission_guard.AREA_UNIT: orders/certificates/issued_certs -> certificates; reports/student_ids ->
    student_affairs; rest shared. «[unit audit]» log until app_keys.json "unit_enforce": true.
  - Client: nicegui_ui/units.py; sidebar hides the other unit's screens once a person has a unit;
    «الوحدة» checkboxes in the staff editor. «هويات الطلبة» is local files: only the sidebar hides it.

Next:
1. SERVER: FULL CertificateManagerUpdate-2.6.9 folder by USB, Update.bat as Administrator
   (backs up the DB, runs 0016, publishes the client update). Check a laptop is offered 2.6.9.
2. Then: staff made admin back to their roles; wrong own-screen lists: per-user editor, untick all,
   save. Sign in as one person per role; after a few days of «ستُرفض» rows: permission_enforce=true.
3. Units: 0017 ran on DEV 2026-12-17; tick one unit for a non-admin, eye-check sidebar; next release carries 0017.
4. Scanner eye-check (الزجاج + المغذّي); «تعديل» restart check in student IDs.
5. Student IDs (2026-12-17, DEV): tatweel/vowel marks fixed in matching + photo search (real files:
   36 -> 37 auto-linked, nothing else changed); new layout (faces on top + «تغيير صورتي البطاقة»). Eye-check.
Build: stash only data/roles_config.json + data/user_roles.json, build, pop.
Rule from user (2026-12-14): ask before anything near a CLAUDE.md rule (secrets, DB writes, downloads).
