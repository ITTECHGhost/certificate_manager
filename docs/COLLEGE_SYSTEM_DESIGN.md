# College system design — what the design canvas says (source of truth for the "why")

Written 2026-12-07 from the 6 boards of the design canvas
(https://claude.ai/code/artifact/7f401b92-0d16-4338-b927-2c600842c431) plus the decisions taken after it.
Read this before planning any archive / units / requests / student-affairs work. Where a later decision
changed the canvas, the **Superseded** notes win. The "how" (tables, waves) is in
`docs/PLAN_archive_merge_2026-12-01.md`.

## 0. Superseded by later decisions (read first)
- **certificate_manager IS the core** (decisions 2026-11-20 and 2026-12-01). The canvas draws it as the
  "documents unit" joined by a small API connector; that is no longer the plan. Server, MySQL, login, units,
  archive and the request engine live in certificate_manager. `registration_web/` (Django, SQLite) is
  temporary: its data moves into MySQL, its screens are rebuilt in the program, then it is retired.
- **Students may submit to ANY unit**, not only their department. A return for correction goes back through the
  **first receiving unit**, which talks to the student. (Canvas boards 02/03 still say "department".)
- **Audit = user + IP + time.** MAC address is NOT recorded (canvas board 00 still says MAC).
- **Archive only at the end**: after print + signature + stamp. Archived: approved, rejected and returned
  requests, internal letters too; incoming letters are archived on arrival. No image is stored before
  printing: data + annotations are kept and the document can be regenerated (print record = template
  version + data snapshot). Later: employee files (thanks letters, penalties, promotions).
- **One program** for staff, screens shown by the employee's units; an employee can be in several units, with
  an admin flag per unit; the SERVER enforces units from the login token, never the client.
- **New screens (archive, inbox, holds) are online-only**; offline certificate printing stays as it is.
- Annotation needs no e-signature. Outgoing number format: still open → configurable.

## 1. Core and modules (board "Architecture")
- One core on the server; each unit is a module; staff see one system: one login, one inbox for all requests,
  one fixed transaction screen.
- Core owns: login, units, roles · unified student record (university number = the one key) · request engine
  (inbox, claim, annotate, route, return for correction, movement log) · archive (signed/stamped copies +
  incoming, viewer) · outgoing/incoming numbering · audit log (user + IP + time for every action) ·
  notifications · a documented API; modules never touch core tables directly.
- Modules: student affairs (registration forms, open file + university number, ID card print, university email
  Excel) · finance (registration fees + receipt number; later instalments, reductions, exemptions) · legal
  (registration pledge; later penalties, open obligations) · documents unit (grades, graduation orders,
  templates, printing = today's certificate_manager) · departments + exam committees (first student requests,
  grade approval) · outgoing/incoming + dean's office (external letters, live stamp; numbers come from the core)
  · any new unit later (HR, employee file) through the same contract.
- **Transaction screen, same frame in every unit**: (1) the request + the unit's own form fields — the only part
  that changes per unit; (2) annotation + routing from the core, always in the same place (preset phrase + free
  text, confidential?, approve / return for correction / reject, next unit suggested); (3) viewer of the
  student's and the request's archived papers (zoom, pan, rotate) + movement log tab.
- Build order on the canvas (batches 0–5) is replaced by the merge plan's waves W0–W6.

## 2. One path for everything (board "Unified")
- Every piece of work is ONE "transaction" through ONE engine, out through ONE output path. Registration, grades,
  clearances, documents and letters are transaction TYPES (templates), not separate systems; the admin adds types
  without code.
- Start: student via an internal web page with QR (enters data, photo, papers; stays "awaiting review", never
  writes to the file directly) · a staff member in any unit creates it for a student or unit · an incoming letter
  gets an incoming number and is scanned on arrival (already signed/stamped).
- Student page protection: college LAN only · login with exam number + ID number · one-time QR · attempt limit ·
  uploaded files checked.
- Engine loop at every unit: receive in the unit inbox (first employee to claim it hides it from colleagues;
  can be withdrawn or redistributed) → review + the unit's work (fills its fields in the student file; automatic
  checks + archive shown beside) → mandatory annotation (approve · note · return for correction · reject; preset
  phrase + text; confidential flag) → route to the next unit (suggested by the type template, employee may change;
  one unit or several in parallel) or return for correction (to the first receiving unit → student/creator fixes
  → goes back automatically to the unit that asked).
- Units are an open list in settings: department, exam committee, scientific assistant, student affairs, finance,
  legal, documents unit, outgoing/incoming, dean's office, + any new unit (the "other" box).
- Output: generate the document/letter from data → outgoing number (external letters only) → print with a QR of
  the transaction number → signature + live stamp (dean's office for external, the responsible person for
  internal) → scan and archive ONCE in the transaction record (QR links it) → close + notify + update the student
  file (status, university number, graduated…).
- Student file = single data source, entered once, read by every unit: personal data (Arabic + English name,
  photo, department, study) · study status (continuing, postponed, transferred, graduated…) · grades (entered and
  approved by the exam committee) · finance record (fees, payments, instalments, reduction/exemption) · legal record
  (pledges, penalties, open obligations) · archive (signed/stamped copies + incoming only).
- Transaction types: **new student registration** (student via QR or student-affairs staff; student affairs first
  check → finance (registration fees) → legal (pledge) → student affairs final approval; output: open file,
  university number, ID card print, university email Excel) · **grade approval** (exam committee; department head →
  (scientific assistant); output: grades locked) · **confirmation / graduation document** (student or any unit; see
  §4; output after automatic check: graduation order, approved grades, current clearance, fees, English name) ·
  **continuation letter, postponement, transfer** (student; usually starts at the department; output: letter, often
  external via outgoing, + study status update) · **incoming letter / internal correspondence** (incoming or any
  unit; by subject; output: a reply letter or archive).
- Repetition removed: student data entered once; one finance and one legal record for the whole study (admission
  and graduation clearances read the same record at request time); "initial approval", "final approval",
  "document check" are annotation steps, not screens; printing + archiving in one place for all transactions;
  one inbox per employee for all work.

## 3. Student lifecycle (board "Lifecycle")
- Registration (student affairs): student fills the form and uploads papers, or staff enter data and scan when the
  student comes → student-affairs check (missing items go back to the student) → open file + university number.
  English name as in the passport, entered by registration (or documents unit later). Status starts "continuing".
  Official fields edited by student affairs only, with a logged reason. No import of old students: entered
  gradually.
- Study, three parallel tracks: grades (exam committee only; per course and attempt, manual or Excel; approval
  locks them; the student sees grades only after approval; a change after approval needs a written reason and the
  old version stays) · finance + legal standing all through study (a finance alert shows to any employee who opens
  the student's request; a clearance = checking an existing record) · requests (continuation, postponement or
  re-enrolment, transfer or hosting; postponement/transfer change the study status).
- Graduation: request needs approved grades + finance and legal clearance → documents unit issues → status
  "graduated".
- Users, units, routing engine, outgoing and archive are built generic so they later serve HR, finance,
  correspondence.

## 4. Graduation document path (board "Graduation") — order is a suggestion, each unit may route elsewhere
1. Student: submits; chooses confirmation or document, language (AR/EN), number of copies; sees status, current
   unit, all non-confidential annotations; may cancel before it is claimed.
2. Department head: checks department requirements; sees student file + grades; annotates → scientific assistant.
   Talks to the student when any unit returns the request for a missing item.
3. Scientific assistant: checks approved grades complete + average; sees the transcript; system warns if a course
   is not approved → documents unit.
4. Documents unit (receive): checks document type, language, copies (may change them) → student affairs; gets it
   back at the end to issue.
5. Student affairs: study status, data correctness, English name as in passport → legal and finance together (or in
   sequence), collects both annotations → documents unit.
6. Legal (parallel with 7): no open pledges/penalties/obligations; sees the legal record; annotates "legally clear"
   or "not clear — reason …".
7. Finance (parallel with 6): nothing outstanding and the document fee paid before issue; alert if instalments or
   a reduction/exemption request exist; annotates "financially clear" or "not clear — remaining … IQD".
8. Documents unit (issue): checks all annotations, fee paid, English name for an English document (enters it if
   missing) → issues from the template, status → "graduated"; external recipient → via outgoing.
- A missing item at any station goes back (via the first receiving unit) to the student.

## 5. Request routing rules (board "Routing")
- One engine for all request types. The system SUGGESTS the next unit from a per-type sequence set by the admin;
  it never forces it.
- Steps: student submits (with attachments; may cancel before claim) → unit receives (first employee to claim it
  hides it from colleagues) → check + mandatory annotation (preset phrase + free text; "confidential" hides it from
  the student) → action: (a) route to one or several units (several: each annotates and returns it to the sender)
  · (b) missing item at the student: return via the first receiving unit with an annotation saying exactly what is
  needed; when completed it goes back to the unit that asked (suggested automatically) · (c) internal completion:
  issue a document or change study status → close + notify · (d) letter to an outside party → outgoing (with the
  outside party's name) → outgoing number + date + print → dean's office signature + live stamp → outgoing uploads
  the stamped scan → archive in the student file → close → notify · (e) reject: written reason mandatory → close +
  notify the student.
- Fixed rules: annotation mandatory at every step, saving name, title, time (+ user, IP); units can add attachments
  (receipt, letter, report); outgoing number from the server only; annotations never printed on the letter;
  Gregorian dates; archive permanent; every movement goes into the movement log, printable separately.
- Withdrawal instead of delegation: no automatic delegation; if the receiving employee is absent, any employee of
  the SENDING unit withdraws the request and re-routes it, at any time before the receiving unit acts; logged.
- Not in v1: deadlines and delay alerts (the inbox shows how long each request has waited); offline work.

## 6. Request states (board "States") — 8 states; routing, withdrawal and parallel sending change the unit, not the state
- draft (at the student) → at a unit → [missing item → awaiting the student (via the first receiving unit) →
  completed → back to the unit] · at a unit → in outgoing (external letter: number + print) → awaiting stamp (dean's
  office) → upload stamped → completed (archived and closed) · at a unit → completed (internal: document or status
  change) · at a unit → rejected (written reason) · draft/at a unit before claim → cancelled (by the student).
- Settled details: absence = withdrawal by the sending unit; claim = first employee; parallel allowed (fallback one
  unit); student sees all non-confidential annotations; English name by registration or documents staff; document
  fee before issue with an alert for instalments/reduction; language and copies chosen by the student, editable by
  the documents unit; no deadlines in v1; annotations not printed, Gregorian only; no import of old data, archive
  permanent; unit order suggested from settings per type.
- Open: outgoing number format and whether it restarts each year → configurable.

## 7. Where things stand in code (2026-12-07)
- certificate_manager 2.6.5: archive of issued documents (`issued_document_files`, migration 0013: signed copy,
  versions via `supersedes_id`, soft delete, archive number typed at archiving), order images (0005), ranking list
  scans (0012), feedback (0009/0011/0014), login tokens in AUDIT mode (0015 `user_sessions`), per-tab permissions,
  student ID cards page, changes-only updates, scanner (WinRT feeder).
- registration_web (Django, SQLite, port 2040): Student, StudentDocument, Hold, Request, RequestStep; unit inbox,
  send with annotation, reject, rejected list, holds view, signed-copy archive, ID card print, email Excel export,
  roster export to certificate_manager bulk import.
- Not built yet: `units` / `personnel_units` + server unit checks, unified archive search (`v_archive_all`),
  incoming/outgoing letters and numbering, the request engine inside certificate_manager, the registration data
  import, the student QR page.
