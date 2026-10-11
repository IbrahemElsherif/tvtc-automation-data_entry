"""
reports_by_sheet.py -- download every student's training record (السجل التدريبي)
from a multi-sheet "كشف كنترول النتيجة" workbook, one output folder per sheet.

Each worksheet (ورقة) in the workbook is an intake/level for the SAME diploma.
This script parses the workbook with compare_grades' parser (merged-cell aware,
see that module's docstring for the layout), then for every student on a sheet
saves their report under:

    files/<sheet name>/<studentName>_<nationalId>_report.png

Unlike compare_grades.py, nothing is compared -- this is download-only. Students
are NOT merged across sheets: someone on two sheets gets a copy in each sheet's
folder, since the folder is the deliverable. Already-downloaded reports are
skipped, so a run can be resumed after a failure.

Run from the repo root with the `automation` env:

    python scripts/reports_by_sheet.py "files/grades/<workbook>.xlsx" --diploma 911
    python scripts/reports_by_sheet.py "files/grades/<workbook>.xlsx" --dry-run
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from compare_grades import (  # noqa: E402
    _ID_RE, _as_id, _text, load_grid, read_grade_workbook,
)

OUTPUT_ROOT = "files"

# Roster-sheet header labels. Some workbooks are not "كشف كنترول النتيجة" control
# sheets at all but plain rosters -- one row per student, with a name column and
# an ID column -- so both shapes are supported (see read_workbook()).
_NAME_LABELS = ("اسم المتدرب", "اسم الطالب", "الاسم")
_ID_LABELS = ("رقم الهوية", "الهوية", "رقم الهويه")


def parse_roster_sheet(ws):
    """Parse a flat roster sheet: a header row with a name and an ID column.

    Padding rows with an empty name/ID (the real workbook has many) are dropped.
    Returns the same shape as compare_grades.parse_sheet(), minus subjects.
    """
    grid = load_grid(ws)
    header_row = name_col = id_col = None
    for r, row in enumerate(grid[:20]):
        cells = [_text(c) for c in row]
        n = next((i for i, c in enumerate(cells) if c in _NAME_LABELS), None)
        i_ = next((i for i, c in enumerate(cells) if c in _ID_LABELS), None)
        if n is not None and i_ is not None:
            header_row, name_col, id_col = r, n, i_
            break
    if header_row is None:
        return _parse_headerless(ws, grid)

    level_col = next(
        (i for i, c in enumerate(_text(x) for x in grid[header_row])
         if c == "المستوى"), None
    )

    students, level = [], None
    for row in grid[header_row + 1:]:
        name = _text(row[name_col]) if name_col < len(row) else ""
        sid = _as_id(row[id_col]) if id_col < len(row) else ""
        if not name or not sid:
            continue
        students.append({"student_id": sid, "name": name, "entries": []})
        if level is None and level_col is not None and level_col < len(row):
            level = _text(row[level_col]) or None

    if not students:
        raise ValueError("no student rows")
    return {"sheet": ws.title, "level": level, "term": None,
            "subjects": [], "students": students}


def _parse_headerless(ws, grid):
    """Rows with no header at all (the الراسبين / التأجيل / طي القيد sheets).

    Finds the column holding national IDs (8+ digits in most rows) and takes the
    nearest column to its left that holds text as the name column.
    """
    id_col = None
    for col in range(max((len(r) for r in grid), default=0)):
        hits = sum(1 for row in grid
                   if col < len(row) and _ID_RE.match(_as_id(row[col])))
        if hits and hits >= max(1, len([r for r in grid if any(r)]) // 2):
            id_col = col
            break
    if id_col is None:
        raise ValueError("no ID column")

    name_col = next(
        (c for c in range(id_col - 1, -1, -1)
         if any(c < len(row) and _text(row[c]) and not _text(row[c])[0].isdigit()
                for row in grid)),
        None,
    )
    if name_col is None:
        raise ValueError("no name column")

    students = []
    for row in grid:
        name = _text(row[name_col]) if name_col < len(row) else ""
        sid = _as_id(row[id_col]) if id_col < len(row) else ""
        if name and _ID_RE.match(sid):
            students.append({"student_id": sid, "name": name, "entries": []})
    if not students:
        raise ValueError("no student rows")
    return {"sheet": ws.title, "level": None, "term": None,
            "subjects": [], "students": students}


def fold_sheets(papers, folds):
    """Merge one sheet's students into another and drop the source sheet.

    Real workbooks carry working copies of a level under a default name
    (the القانون workbook has "Sheet1" = المستوى الخامس plus one extra student).
    Folding keeps that extra student without creating a duplicate folder;
    students already present in the destination are not added twice.

    folds: {source sheet name: destination sheet name}
    """
    by_name = {p["sheet"]: p for p in papers}
    for src, dst in folds.items():
        if src not in by_name:
            raise SystemExit(f"--fold source sheet not found: {src!r}")
        if dst not in by_name:
            raise SystemExit(f"--fold destination sheet not found: {dst!r}")
        have = {s["student_id"] for s in by_name[dst]["students"]}
        added = [s for s in by_name[src]["students"] if s["student_id"] not in have]
        by_name[dst]["students"].extend(added)
        print(f"  folded '{src}' into '{dst}': +{len(added)} student(s), "
              f"{len(by_name[src]['students']) - len(added)} already there")
    return [p for p in papers if p["sheet"] not in folds]


def read_workbook(path, sheets=None):
    """Read the workbook as control sheets, falling back to roster sheets.

    Returns (papers, skipped) -- same contract as read_grade_workbook().
    """
    papers, skipped = read_grade_workbook(path, sheets=sheets)
    if not skipped:
        return papers, skipped

    from openpyxl import load_workbook
    wb = load_workbook(path, data_only=True, read_only=False)
    recovered, still_skipped = [], []
    for name, reason in skipped:
        try:
            recovered.append(parse_roster_sheet(wb[name]))
        except ValueError as exc:
            still_skipped.append((name, f"{reason}; roster: {exc}"))

    # Keep workbook order.
    order = {n: i for i, n in enumerate(wb.sheetnames)}
    papers = sorted(papers + recovered, key=lambda p: order.get(p["sheet"], 0))
    return papers, still_skipped


def sheet_students(paper):
    """Students on one sheet, deduped by national ID, in sheet order."""
    seen, out = set(), []
    for student in paper["students"]:
        sid = student["student_id"]
        if sid in seen:
            continue
        seen.add(sid)
        out.append((student["name"], sid))
    return out


def dry_run(excel_path, sheets=None, folds=None):
    """Parse the workbook and print what would be downloaded -- no Chrome."""
    papers, skipped = read_workbook(excel_path, sheets=sheets)
    print(f"Workbook: {excel_path}")
    if folds:
        papers = fold_sheets(papers, folds)
    total = 0
    for paper in papers:
        students = sheet_students(paper)
        total += len(students)
        folder = os.path.join(OUTPUT_ROOT, sanitize(paper["sheet"]))
        print(f"\n[{paper['sheet']}] level {paper['level']} -> {folder}")
        print(f"  {len(students)} student(s)")
        for name, sid in students[:5]:
            print(f"    - {name} | {sid}")
        if len(students) > 5:
            print(f"    ... and {len(students) - 5} more")
    for name, reason in skipped:
        print(f"\n  ! skipped sheet '{name}': {reason}")
    print(f"\nTotal reports to download: {total}")


def sanitize(name):
    """Windows-safe folder name (deferred import: student_report opens Chrome)."""
    import re
    return re.sub(r'[\/*?:"<>|]', "_", str(name)).strip()


def run(excel_path, diploma_value, output_format="screenshot",
        sheets=None, limit=None, refresh=False, folds=None):
    """Parse the workbook and download every student's report, sheet by sheet."""
    # Imported here, not at module scope: importing student_report launches
    # Chrome and blocks on login, which --dry-run must not do.
    import student_report as sr

    papers, skipped = read_workbook(excel_path, sheets=sheets)
    if not papers:
        raise SystemExit(f"No control sheets found in {excel_path}.")
    if folds:
        papers = fold_sheets(papers, folds)

    plan, info = sr.resolve_diploma(diploma_value)
    if not plan:
        raise SystemExit(f"Unrecognised diploma '{diploma_value}'. "
                         f"Known plans: {', '.join(sr.DIPLOMAS)}")

    ext = "pdf" if output_format == "pdf" else "png"
    print(f"Workbook: {excel_path}")
    print(f"Diploma: {info['name']} ({plan})")
    print(f"Sheets: {len(papers)}")
    for name, reason in skipped:
        print(f"  ! skipped sheet '{name}': {reason}")

    done = failed = skipped_existing = 0

    for paper in papers:
        students = sheet_students(paper)
        folder = os.path.join(OUTPUT_ROOT, sanitize(paper["sheet"]))
        os.makedirs(folder, exist_ok=True)
        print(f"\n=== [{paper['sheet']}] level {paper['level']} | "
              f"{len(students)} student(s) -> {folder} ===")

        for i, (name, sid) in enumerate(students, start=1):
            if limit and done + failed + skipped_existing >= limit:
                print(f"\nStopping after {limit} students (--limit).")
                return summary(done, failed, skipped_existing)

            target = os.path.join(folder, f"{name}_{sid}_report.{ext}")
            if os.path.exists(target) and not refresh:
                print(f"[{i}/{len(students)}] {name} | {sid} -- already saved, skipping.")
                skipped_existing += 1
                continue

            print(f"[{i}/{len(students)}] {name} | {sid}")
            main_tab = sr.driver.current_window_handle
            try:
                sr.capture_report(name, sid, plan, info, folder,
                                  output_format, main_tab)
                done += 1
            except Exception as exc:  # noqa: BLE001 -- one bad student must not stop the run
                print(f"  !! Failed: {type(exc).__name__}: {exc}")
                failed += 1
                try:
                    sr.driver.save_screenshot(
                        os.path.join(folder, f"ERROR_{sanitize(name)}_{sid}.png")
                    )
                except Exception:  # noqa: BLE001 -- screenshot is best-effort
                    pass

            # Back to the search page for the next student.
            try:
                if sr.driver.current_window_handle != main_tab:
                    sr.driver.close()
                sr.driver.switch_to.window(main_tab)
                sr.driver.get(sr.TARGET_URL)
            except Exception as exc:  # noqa: BLE001
                print(f"  !! Could not return to the search page: {exc}")

    return summary(done, failed, skipped_existing)


def summary(done, failed, skipped_existing):
    print(f"\nDone. saved={done} failed={failed} already-present={skipped_existing}")


def parse_args():
    p = argparse.ArgumentParser(
        description="Download TVTC training records for every student in a "
                    "multi-sheet grades workbook, one folder per sheet."
    )
    p.add_argument("excel", help="path to the .xlsx workbook")
    p.add_argument("--diploma", default="911",
                   help="plan number or Arabic name (default: 911 إدارة السلامة)")
    p.add_argument("--sheet", action="append", dest="sheets",
                   help="restrict to this sheet (repeatable)")
    p.add_argument("--format", choices=["screenshot", "pdf"], default="screenshot",
                   dest="output_format")
    p.add_argument("--limit", type=int, help="stop after N students (testing)")
    p.add_argument("--fold", action="append", dest="folds", metavar="SRC=DST",
                   help="merge sheet SRC's students into sheet DST and drop SRC "
                        "(repeatable), e.g. --fold \"Sheet1=المستوى الخامس\"")
    p.add_argument("--refresh", action="store_true",
                   help="re-download everything, overwriting existing reports "
                        "(default: skip students already saved)")
    p.add_argument("--dry-run", action="store_true",
                   help="parse and print only -- does not open Chrome")
    return p.parse_args()


if __name__ == "__main__":
    args = parse_args()
    folds = dict(f.split("=", 1) for f in args.folds) if args.folds else None
    if args.dry_run:
        dry_run(args.excel, sheets=args.sheets, folds=folds)
    else:
        run(args.excel, args.diploma, output_format=args.output_format,
            sheets=args.sheets, limit=args.limit, refresh=args.refresh,
            folds=folds)
