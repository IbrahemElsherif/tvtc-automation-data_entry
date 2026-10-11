# Mission

## Purpose

This project is a tool for institute staff. Staff use it to fetch, store and
verify TVTC training records ("السجل التدريبي") for students in every TLI branch.

The TVTC portal (`pt-web.tvtc.gov.sa`) has no API. The tool drives the portal
with Selenium and a logged-in Chrome profile on one machine.

## Primary user

Institute staff who manage student records across TLI branches. They are not
developers. They must be able to get a report or a grade check without running
Python scripts.

## Core jobs

1. **Fetch** a student's training record from TVTC and save it as a screenshot
   or PDF.
2. **Store** each report as a file on disk, indexed by national ID, branch,
   diploma and level.
3. **Verify** grades. Compare a "كشف كنترول النتيجة" workbook against the live
   record and list every difference.
4. **Find** an existing report fast. If the report is missing, fetch it.

## Principles

- **National ID is the key.** Match students by `nationalId`, never by name.
- **Reports stay as files.** The database holds metadata and a file path, not
  image data.
- **Never commit student data.** Names, IDs, grades and reports stay out of git.
- **One browser, one report at a time.** Selenium is not concurrent. Serialize
  all portal access behind one driver.
- **Runs are resumable.** A batch run skips reports that already exist, so a
  failed run can continue.
- **Arabic text is data.** Keep Arabic literals exact. Normalize spelling
  variants (hamza, spaces around "و") only where the code matches names.

## Out of scope

- Changing data on the TVTC portal, except the existing class-enrolment
  scripts.
- Access for students or the public.
- Hosting in the cloud. The tool needs the local logged-in Chrome profile.
