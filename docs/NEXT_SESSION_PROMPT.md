# Next session (written 2026-12-08, SERVER laptop)

Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: release 2.6.0 is on the server. All commits up to b331948 are pushed.

1. DONE 2026-11-24: Canon MF270 feeder now scans through WinRT (Windows Scan app API via PowerShell);
   real test 3 sheets -> 3-page PDF from scanner.py. User to confirm once in the app (py -3 main.py).
2. DONE 2026-11-23: order numbers normalized on the server; order 138 merged by hand.
3. Then build 2.6.1 (changes-only zip from dist\manifest_v2.6.0.json) - ask first; stash templets/ changes.
4. DONE 2026-11-23: migration 0014 run on the dev DB.
5. Waiting on user: rankings table photos (CSV columns + Gemini prompt).
6. Later: per-user login token (migration 0008).
7. Student ID tool (tools/student_ids/make_ids.py, committed 2026-11-29): incremental (issued.csv),
   corrections.xlsx, manual_photos\<email>.jpg, suggested photos in problems.xlsx. Exe built to
   F:\CR_PY\student_ids_build\dist\make_ids.exe (not in git). Test copies: student_ids_build\test*
   (real data - user to delete). NOTE: the 2.6.2 release stash had swept this file; restored from stash@{0}.
8. Next (user wants): student affairs (registration_web) merged with the main app - plan first.

9. DONE 2026-12-08: English certificate Arabic-Indic digits fixed (utils/docx_ltr.py drops w:hint="cs";
   office_automation ArabicNumeral 3->2). DONE same day: English certificate refused with a warning when full_name_en is empty.
10. DONE 2026-12-08: English detection: certificate_screen + template_constants (2 places) now use
   utils.docx_ltr.is_english_template («En» as a whole part, or «English»); «evening» no longer counts.
   To check on Windows: print a «postgrad - evening - Ar» certificate -> Arabic digits and grade words.

Never commit the user's templets/ changes. Tests: `py -3 -m pytest -q` (test_api_golden known failing).
