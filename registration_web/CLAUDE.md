# CLAUDE.md — registration_web (Track B registration)

Loaded on top of the root `CLAUDE.md` (workflow, git, safety rules there still apply). Rules here are for this folder only.

## Map
- SEPARATE Django 5.2 program. Own SQLite DB + uploads in `REGWEB_DATA_DIR` (default `F:\CR_PY\registration_data`, outside the repo). Never touches MySQL or certificate_manager code.
- `regweb/` settings (env vars: REGWEB_SECRET_KEY, REGWEB_DEBUG, REGWEB_ALLOWED_HOSTS).
- `registry/` models (Student, StudentDocument, Hold, Request, RequestStep, signed copies), `services.py` (hold ownership, send_request), views (inbox, rejected, holds, export, roster, card), `admin.py` (Arabic).
- Management commands: `backup_regweb`, `create_trial_users`, `sweep_parts`.
- Server: Windows service `RegWebRegistration` (`install_service.ps1`, `regweb_service.py`), port 2040, LAN only; nightly `regweb_backup.bat` 02:00. Restore: `RESTORE.md`.
- Venv: `registration_web\.venv`. Tests: `cd registration_web; .venv\Scripts\python -m pytest -q`.

## Rules
- DB changes only through Django migrations in `registry/migrations/`; never edit an applied migration. Applied on the server with `manage.py migrate` by the user.
- Units see only their own data: filter by the user's unit BEFORE search/pagination; only the unit holding a request may move it; only the owning unit lifts a hold. Student Affairs is the only read-all unit. Every such rule has a test.
- One request = one transaction (`transaction.atomic`). Uploads: temp `.part` file → rename after commit.
- Soft delete only for documents and signed copies.
- Interface text in Arabic, RTL.
- The roster export must stay readable by certificate_manager's `parse_students_file` (test covers it).
- Never commit anything from `REGWEB_DATA_DIR`, `trial_users.json`, or real student files.
