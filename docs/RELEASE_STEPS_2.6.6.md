# Release 2.6.6 — steps for the DEV laptop (written 2026-12-08 on the SERVER laptop)

Why: three client-only fixes on `main` must reach every client laptop (no server or DB change):
- 80870dc English certificate: Arabic-Indic digits in order number / average fixed.
- c4fd2f2 English certificate refused (warning) when the student has no English name.
- 2553f6c "postgrad - evening - Ar" templates were treated as English.

Installed version is 2.6.5. 2.6.6 is a suggestion: the user decides the number.
Ask the user before starting the build (CLAUDE.md).

In `F:\CR_PY\certificate_manager` (Command Prompt or PowerShell):

1. Get the fixes:
   `git checkout main` then `git pull`
2. The build refuses a dirty tree; the user's templets/ edits must NOT be committed:
   `git stash push -- templets`
3. Version + commit:
   `py -3 scripts\set_version.py 2.6.6`
   `git commit -am "release: 2.6.6"`
4. Build (tests, exe, update zip, Setup -> `dist\release\2.6.6\`):
   `scripts\build_release.bat`
   Keep `dist\manifest_v2.6.6.json` (base of the next small update).
5. Publish to the server (asks once for the update text, e.g. «إصلاح الوثائق الإنكليزية»):
   `certificate_manager_api\publish_client_update.bat`
6. Bring the template edits back:
   `git stash pop`

Then each client shows the update and installs it with "Update now".
Check after updating one laptop: English certificate -> normal digits and name;
student without English name -> warning; "postgrad - evening - Ar" -> Arabic digits and grade words.
More background: `.ai/releases.md` ("How a client release is made", changes-only update).
