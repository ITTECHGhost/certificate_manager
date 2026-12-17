# Split Student Affairs (شؤون الطلبة) from Certificates (وحدة الوثائق) — plan, 2026-12-15 (DEV)
Status: OK'd 2026-12-15 («do all»). Steps 1–4 built on DEV (tests only); 0017 NOT run on any DB; step 5 is yours.

## 1. Inventory (today: one program, one DB, one role list) — split decided by user 2026-12-15 (screenshots)
| | Student Affairs only | Certificates only | Shared (both units, role keys decide) |
|---|---|---|---|
| Sidebar | «تقارير الطلاب», «هويات الطلبة» | «أوامر التخرج», «إصدار كتاب», «سجل الوثائق الصادرة» | الرئيسية, الطلاب, المواد الدراسية, الملاحظات, الإعدادات |
| Screens | reports_screen, student_ids_screen (+tools/student_ids) | graduation_orders + order_workspace, scanned_orders_import, extraction_review, certificate_screen, issued_certificates (+archive, scan) | dashboard, students (+bulk import, rankings view), courses, study_routines, feedback, settings, personnel |
| Routers | reports | graduation, order_images, certificates, issued_certificates, issued_doc_files, templates | students, bulk_import, thesis, academic, official_rankings, courses, study_routines, departments, study_systems, settings, personnel, sync, feedback |
| Tables | none of its own (reads students/enrollments) | graduation_orders(+_images), issued_certificates, issued_document_files | students, enrollments, thesis_records, academic_periods, courses, study_routines*, departments, study_systems, official_ranking_*, settings, personnel… |
| Perm keys | reports:*, student_ids:view | orders:*, certificates:issue, issued_certs:* | students:*, courses:*, rankings:*, departments:*, personnel:*, settings:* |
| Templates | none | all of templets/ (untouched) | — |
- Open: official rankings («قوائم الترتيب», inside students today) — shared unless you say otherwise.
- registration_web (Django) is already Student Affairs' web front; its roster export feeds bulk import here. No change.
- Default roles: registrar + dept_head + auditor ≈ Student Affairs; cert_officer + signer ≈ Certificates; admin, user = both.
- Server checks today: permission_guard._ROUTES maps path → area key (write), _READ_ROUTES (read); ENFORCE still False.
- Gaps: no unit concept in DB (0008 "units/personnel_units" was planned, never written; next free number is 0017).

## 2. Options
a. **One program, two units** (units + personnel_units, 0017). Each unit sees its screens; the other unit sees shared student data read-only.
   Cost: ~5 small steps. Risk: low — reuses permission_guard, one exe, one updater, one DB. Users: same program; sidebar shows fewer screens.
b. **Separate Student Affairs program** (own folder + CLAUDE.md), same MySQL via the API.
   Cost: high — second NiceGUI client, build, installer, updater, sync_engine copy. Risk: medium (two clients editing the same tables, version drift). Users: two programs to install/update.
c. **Separate programs and databases** + export/import.
   Cost: highest. Risk: high — two copies of student truth, names/grades drift, certificates printed from stale data. Users: manual export every time.
**Recommend a.** The units share students/enrollments every day; a unit boundary enforced by the server gives the split without copying data or code. b can still follow later on top of a (the server rules stay the same).

## 3. Plan for option a (each step shippable alone)
1. **Migration 0017** `sql/migrations/0017_units.sql` + `sql/fixes/rollback_0017_units.sql`:
   `units` (id, code UNIQUE, name_ar, name_en, deleted_at); seed `student_affairs`, `certificates`.
   `personnel_units` (id, personnel_id, unit_id, is_unit_admin, deleted_at, `active_key` generated = IF(deleted_at IS NULL,1,NULL), UNIQUE(personnel_id, unit_id, active_key)).
   No CTE/IF NOT EXISTS column. Nothing reads it yet. User runs on DEV after mysqldump.
2. **API + personnel screen**: routers/personnel.py GET/PUT `/personnel/{id}/units` (one transaction, soft delete, personnel:manage); checkboxes in personnel_screen. Tests: tests/test_personnel_units.py.
3. **Server unit check, audit only**: `AREA_UNIT` map in permission_guard (reports, student_ids → student_affairs; orders, certificates, issued_certs → certificates; everything else shared = role keys only). Reads and writes of a unit-only area need that unit (admin bypasses). Log `[unit audit] would deny`, flag `unit_enforce` in app_keys.json (off). Also check /sync replay and /sp/write (_SP_AREAS) — both skip the route table today. Tests: tests/test_permission_guard_units.py, test_all_or_nothing unchanged.
4. **Client**: sidebar hides the other unit's 2–3 screens (nicegui_ui/state, by the user's units); shared screens unchanged. UI only; server already decides.
5. **Turn on** `unit_enforce` on the SERVER after a few days of clean audit lines (with permission_enforce, same procedure).
6. Later (optional): default roles renamed per unit; registration_web roster import button only for Student Affairs.

## Needs your decision
- Decided 2026-12-15: graduation orders = Certificates; students, grades, courses = shared (both edit, per role keys).
- D1: a person in BOTH units (e.g. you) — allowed via personnel_units (many rows). Fine?
- Release/version bump after step 3 or 4: only when you say.
