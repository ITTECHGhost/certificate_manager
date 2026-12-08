# Next session (written 2026-12-08, SERVER laptop)

Read CLAUDE.md, docs/TODO.md, then this. Do not re-scan the codebase.

State: installed release 2.6.5. main is at 2553f6c (all pushed).

0. DEV LAPTOP, FIRST: build and publish release 2.6.6 for all clients — steps in
   docs/RELEASE_STEPS_2.6.6.md (ask the user before building; stash templets/ first).
1. DONE 2026-12-08: English certificate Arabic-Indic digits fixed (utils/docx_ltr.py drops w:hint="cs";
   office_automation ArabicNumeral 3->2). English certificate refused with a warning when full_name_en is empty.
2. DONE 2026-12-08: English detection: certificate_screen + template_constants use
   utils.docx_ltr.is_english_template («En» as a whole part, or «English»); «evening» no longer counts.
   Check after the update: a «postgrad - evening - Ar» certificate -> Arabic digits and grade words.
3. Check: were evening postgrad certificates issued with English digits before this? (reprint?)
4. Waiting on user: rankings table photos (CSV columns + Gemini prompt).
5. Student ID tool (tools/student_ids/make_ids.py): exe in F:\CR_PY\student_ids_build\dist (not in git);
   test copies student_ids_build\test* hold real data - user to delete.
6. Next (user wants): student affairs (registration_web) merged with the main app - plan first.

Never commit the user's templets/ changes. Tests: `py -3 -m pytest -q` (test_api_golden known failing).
