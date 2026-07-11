# pylint: disable=anomalous-backslash-in-string
"""
review_backlog.py -- review the EXISTING report PNG screenshots you already have.

For each student_reports/<level>/<name>_<id>_report.png (skipping ERROR_*), it
reads name + ID from the filename, OCRs the image into a StudentReport, then runs
the same criteria (report_review.evaluate_report) and writes the same Excel
summary as the live DOM path -- but tagged source="ocr".

OCR reliably reads the Latin-digit numbers (scores, GPA, hours). Arabic course
names are recognised only approximately, so every OCR report carries a note so it
still gets a manual glance, and subject-name validation is best-effort.

Requirements (install once):
  pip install pytesseract pillow
  Tesseract-OCR with the Arabic language pack ('ara'):
    https://github.com/UB-Mannheim/tesseract/wiki  (Windows installer)
  If tesseract.exe isn't on PATH, set TESSERACT_CMD below or the env var.

Run:  python review_backlog.py            # all levels under student_reports/
      python review_backlog.py level1     # just one level folder
"""
import os
import re
import sys
import glob

import report_review as rr
from report_review import Subject, Semester, StudentReport

# If tesseract isn't on PATH, point to it here (or set env TESSERACT_CMD).
# Falls back to the default Windows install path so no config is usually needed.
_DEFAULT_TESS = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
TESSERACT_CMD = os.environ.get("TESSERACT_CMD", "") or (
    _DEFAULT_TESS if os.path.exists(_DEFAULT_TESS) else ""
)

REPORTS_ROOT = "student_reports"
OCR_NOTE = "مستخرج عبر OCR — يُنصح بمراجعة المقررات يدويًا"


def _ensure_tesseract():
    """Import OCR deps lazily and return the pytesseract module (with a clear
    error if anything is missing)."""
    try:
        import pytesseract  # noqa: F401  pylint: disable=import-outside-toplevel
        from PIL import Image  # noqa: F401  pylint: disable=import-outside-toplevel
    except ImportError as exc:
        raise SystemExit(
            "OCR dependencies missing. Install with:\n"
            "  pip install pytesseract pillow\n"
            "and install Tesseract-OCR with the Arabic ('ara') language pack.\n"
            f"(import error: {exc})"
        )
    import pytesseract
    if TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
    return pytesseract


def parse_filename(path: str):
    """'.../ابراهيم ... المحمود_1096525975_report.png' -> (name, id).

    Also handles the ERROR_ prefix that student_report.py uses when a training
    record could not be opened: 'ERROR_<name>_<id>.png' -> (name, id).
    """
    base = os.path.splitext(os.path.basename(path))[0]
    if base.startswith("ERROR_"):
        base = base[len("ERROR_"):]
    base = base[:-len("_report")] if base.endswith("_report") else base
    m = re.match(r"^(.*)_(\d+)$", base)
    if m:
        return m.group(1).strip(), m.group(2)
    return base.strip(), ""


def _ocr_lines(path: str):
    """OCR the image and return one dict per line, in top->bottom order:
        {"text": rendered RTL text, "words": [(center_x, word), ...] right->left}

    The report is Arabic (RTL): Tesseract emits word boxes, so we sort each
    line's words by center-x DESCENDING to read them right-to-left. The per-word
    x positions also let us pick a value out of a specific table column."""
    pytesseract = _ensure_tesseract()
    from PIL import Image

    img = Image.open(path)
    # Upscale -- the screenshots are not high-DPI and OCR benefits from it.
    if img.width < 2600:
        scale = 2600 / img.width
        img = img.resize((int(img.width * scale), int(img.height * scale)))

    data = pytesseract.image_to_data(
        img, lang="ara+eng", config="--psm 6",
        output_type=pytesseract.Output.DICT,
    )
    groups: dict[tuple, list] = {}
    for i in range(len(data["text"])):
        word = (data["text"][i] or "").strip()
        try:
            conf = float(data["conf"][i])
        except (ValueError, TypeError):
            conf = -1
        if not word or conf < 0:
            continue
        cx = data["left"][i] + data["width"][i] / 2
        cy = data["top"][i] + data["height"][i] / 2
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        groups.setdefault(key, []).append((cx, cy, word))

    lines = []
    for words in groups.values():
        words.sort(key=lambda w: -w[0])  # right-to-left
        text = " ".join(w[2] for w in words)
        cy = sum(w[1] for w in words) / len(words)
        lines.append({"text": text, "words": [(w[0], w[2]) for w in words], "cy": cy})
    lines.sort(key=lambda ln: ln["cy"])
    return lines


def _col_x(line: dict, label: str):
    """Center-x of the header word matching `label`, or None."""
    key = rr.normalize_arabic(label)
    for cx, word in line["words"]:
        if key and key in rr.normalize_arabic(word):
            return cx
    return None


def ocr_report_png(path: str, level: int | None = None) -> StudentReport:
    """OCR one report PNG into a StudentReport (source='ocr').

    Numbers (score/GPA) are read by COLUMN position so the score isn't confused
    with the weight; Arabic course names are best-effort. Each semester is the
    block of course rows between a course-table header line (carries 'الدرجة' +
    'المقرر') and the following 'المعدل الفصلي' (GPA) line.
    """
    name, student_id = parse_filename(path)
    report = StudentReport(
        student_id=student_id, name=name, source="ocr", notes=OCR_NOTE
    )
    lines = _ocr_lines(path)
    norm = [rr.normalize_arabic(ln["text"]) for ln in lines]
    full = " ".join(norm)

    # Status: positively detect a known value anywhere (avoids garbled false flags).
    for status in ("مستمر", "خريج", "منقطع", "مفصول", "معتذر", "منسحب", "متعثر"):
        if rr.normalize_arabic(status) in full:
            report.status = status
            break

    code_lbl = rr.normalize_arabic("المقرر")
    score_lbl = rr.normalize_arabic("الدرجة")
    hours_lbl = rr.normalize_arabic("الساعات")
    gpa_lbl = rr.normalize_arabic("المعدل")
    passed_lbl = rr.normalize_arabic("المجتازة")
    arabic_re = re.compile(r"[؀-ۿ]")
    num_re = re.compile(r"^\d+(?:\.\d+)?$")

    header_idxs = [i for i, n in enumerate(norm) if score_lbl in n and code_lbl in n]
    for h in header_idxs:
        score_x = _col_x(lines[h], "الدرجة")
        hours_x = _col_x(lines[h], "الساعات")
        gpa_i = next(
            (i for i in range(h + 1, len(lines))
             if gpa_lbl in norm[i] and re.search(r"\d", lines[i]["text"])),
            None,
        )
        end = gpa_i if gpa_i is not None else len(lines)
        sem = Semester()
        for i in range(h + 1, end):
            if passed_lbl in norm[i] or gpa_lbl in norm[i]:
                continue
            words = lines[i]["words"]
            # Score = integer 0..100 whose column is closest to the الدرجة header
            # (so the weight, e.g. 4.5/45, in another column isn't mistaken for it).
            nums = [(cx, rr.to_float(w)) for cx, w in words if num_re.match(w)]
            cands = [
                (abs(cx - score_x), val) for cx, val in nums
                if val is not None and 0 <= val <= 100 and val == int(val)
            ] if score_x is not None else []
            score = min(cands)[1] if cands else None
            # Course code + name = Arabic words to the right of the الساعات column.
            if hours_x is not None:
                name_words = [w for cx, w in words if cx > hours_x and arabic_re.search(w)]
            else:
                name_words = [w for cx, w in words if arabic_re.search(w)]
            subj_name = " ".join(name_words).strip()
            if score is None or not subj_name:
                continue
            sem.subjects.append(Subject(name=subj_name, score=score))

        if gpa_i is not None:
            g = re.findall(r"\d+(?:\.\d+)?", lines[gpa_i]["text"])
            sem.gpa = rr.to_float(g[0]) if g else None
            p_i = next((j for j in range(gpa_i, min(gpa_i + 4, len(lines)))
                        if passed_lbl in norm[j]), None)
            if p_i is not None:
                pn = re.findall(r"\d+", lines[p_i]["text"])
                sem.passed_hours = rr.to_float(pn[-1]) if pn else None
        if sem.subjects:
            report.semesters.append(sem)
    return report


def _level_from_folder(folder_name: str):
    m = re.search(r"(\d+)", folder_name)
    return int(m.group(1)) if m else None


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    base_dir = os.path.join(REPORTS_ROOT, only or "*")
    report_paths = sorted(glob.glob(os.path.join(base_dir, "*_report.png")))
    error_paths = sorted(glob.glob(os.path.join(base_dir, "ERROR_*.png")))
    if not report_paths and not error_paths:
        raise SystemExit(f"No report PNGs found under {base_dir}")

    expected = rr.load_expected_subjects()
    all_summary, all_detail = [], []
    for path in report_paths:
        level = _level_from_folder(os.path.basename(os.path.dirname(path)))
        print(f"OCR: [{level}] {os.path.basename(path)}")
        try:
            report = ocr_report_png(path, level)
        except SystemExit:
            raise
        except Exception as exc:  # pylint: disable=broad-except
            print(f"  ! failed: {exc}")
            continue
        flags = rr.evaluate_report(report, level, expected)
        s_rows, d_rows = rr.build_rows(report, level, flags)
        all_summary.extend(s_rows)
        all_detail.extend(d_rows)

    # ERROR_ screenshots = students whose training record could not be opened
    # (e.g. not registered in the target diploma). Flag them, don't skip them.
    for path in error_paths:
        level = _level_from_folder(os.path.basename(os.path.dirname(path)))
        name, student_id = parse_filename(path)
        print(f"ERROR: [{level}] {os.path.basename(path)} -> flagged as not registered")
        s_rows, d_rows = rr.build_error_row(student_id, name, level, source="ocr")
        all_summary.extend(s_rows)
        all_detail.extend(d_rows)

    out = os.path.join(REPORTS_ROOT, "review_summary_ocr.xlsx")
    rr.write_summary(all_summary, all_detail, out)


if __name__ == "__main__":
    main()
