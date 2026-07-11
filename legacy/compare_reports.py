# pylint: disable=anomalous-backslash-in-string
"""
This script compares student report images to verify that all students have the same courses.
It uses Tesseract OCR to extract Arabic text from images and compares against a reference report.
"""

import os
import re
from pathlib import Path
import pytesseract
from PIL import Image
import pandas as pd

# Configure Tesseract path for Windows (update if installed elsewhere)
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# ============== CONFIGURATION ==============
REPORTS_FOLDER = "student_reports/level1"
REFERENCE_REPORT = "student_reports/level1/reference_report.png"  # <-- UPDATE THIS with your reference image path
OUTPUT_EXCEL = "comparison_results.xlsx"

# ============== FUNCTIONS ==============


def extract_text_from_image(image_path: str) -> str:
    """
    Extract Arabic text from an image using Tesseract OCR.

    Args:
        image_path: Path to the image file

    Returns:
        Extracted text as a string
    """
    try:
        img = Image.open(image_path)
        # Use Arabic language pack (ara) - make sure it's installed
        text = pytesseract.image_to_string(img, lang="ara")
        return text
    except Exception as e:
        print(f"Error extracting text from {image_path}: {e}")
        return ""


def extract_courses_from_text(text: str) -> set:
    """
    Extract course names from the OCR text.
    This function can be customized based on your report structure.

    Args:
        text: Raw OCR text

    Returns:
        Set of course names found in the text
    """
    # Split text into lines and clean up
    lines = text.strip().split("\n")
    courses = set()

    for line in lines:
        # Clean the line - remove extra whitespace
        cleaned = line.strip()

        # Skip empty lines or very short lines (likely noise)
        if len(cleaned) < 3:
            continue

        # Skip lines that are likely headers or metadata
        # You can customize these patterns based on your reports
        skip_patterns = [
            "السجل التدريبي",  # Training Record
            "اسم المتدرب",  # Trainee Name
            "رقم الهوية",  # ID Number
            "المعهد",  # Institute
            "التاريخ",  # Date
            "الصفحة",  # Page
        ]

        should_skip = False
        for pattern in skip_patterns:
            if pattern in cleaned:
                should_skip = True
                break

        if not should_skip and cleaned:
            courses.add(cleaned)

    return courses


def compare_with_reference(reference_courses: set, student_courses: set) -> dict:
    """
    Compare a student's courses with the reference courses.

    Args:
        reference_courses: Set of courses from reference report
        student_courses: Set of courses from student report

    Returns:
        Dictionary with comparison results
    """
    missing = reference_courses - student_courses
    extra = student_courses - reference_courses
    matching = reference_courses & student_courses

    return {
        "matching_count": len(matching),
        "missing_courses": missing,
        "extra_courses": extra,
        "is_match": len(missing) == 0 and len(extra) == 0,
        "match_percentage": (len(matching) / len(reference_courses) * 100)
        if reference_courses
        else 0,
    }


def main():
    """Main function to compare all student reports."""

    print("=" * 60)
    print("Student Report Comparison Tool")
    print("=" * 60)

    # Check if reference report exists
    if not os.path.exists(REFERENCE_REPORT):
        print(f"\n❌ ERROR: Reference report not found at: {REFERENCE_REPORT}")
        print("Please update the REFERENCE_REPORT path in the script.")
        return

    # Extract courses from reference report
    print(f"\n📄 Reading reference report: {REFERENCE_REPORT}")
    reference_text = extract_text_from_image(REFERENCE_REPORT)
    reference_courses = extract_courses_from_text(reference_text)

    print(f"✅ Found {len(reference_courses)} items in reference report")
    print("\nReference courses/items:")
    for course in sorted(reference_courses):
        print(f"  • {course}")

    # Get all report images
    report_files = []
    for file in Path(REPORTS_FOLDER).glob("*.png"):
        if str(file) != REFERENCE_REPORT:
            report_files.append(file)

    if not report_files:
        print(f"\n❌ No report images found in: {REPORTS_FOLDER}")
        return

    print(f"\n📁 Found {len(report_files)} student reports to compare")
    print("-" * 60)

    # Compare each student report
    results = []

    for report_path in report_files:
        filename = report_path.name
        print(f"\n🔍 Processing: {filename}")

        # Extract text and courses
        student_text = extract_text_from_image(str(report_path))
        student_courses = extract_courses_from_text(student_text)

        # Compare with reference
        comparison = compare_with_reference(reference_courses, student_courses)

        # Display results
        if comparison["is_match"]:
            print(
                f"   ✅ MATCH - All courses present ({comparison['match_percentage']:.1f}%)"
            )
        else:
            print(f"   ⚠️ MISMATCH - Match: {comparison['match_percentage']:.1f}%")

            if comparison["missing_courses"]:
                print(f"   ❌ Missing courses ({len(comparison['missing_courses'])}):")
                for course in comparison["missing_courses"]:
                    print(f"      - {course}")

            if comparison["extra_courses"]:
                print(f"   ➕ Extra courses ({len(comparison['extra_courses'])}):")
                for course in comparison["extra_courses"]:
                    print(f"      + {course}")

        # Store results
        results.append(
            {
                "filename": filename,
                "is_match": comparison["is_match"],
                "match_percentage": comparison["match_percentage"],
                "matching_count": comparison["matching_count"],
                "missing_count": len(comparison["missing_courses"]),
                "extra_count": len(comparison["extra_courses"]),
                "missing_courses": " | ".join(comparison["missing_courses"])
                if comparison["missing_courses"]
                else "",
                "extra_courses": " | ".join(comparison["extra_courses"])
                if comparison["extra_courses"]
                else "",
            }
        )

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)

    total = len(results)
    matches = sum(1 for r in results if r["is_match"])
    mismatches = total - matches

    print(f"Total reports compared: {total}")
    print(f"✅ Matching reports: {matches}")
    print(f"⚠️ Mismatching reports: {mismatches}")

    # Save results to Excel
    if results:
        df = pd.DataFrame(results)
        df.to_excel(OUTPUT_EXCEL, index=False)
        print(f"\n📊 Results saved to: {OUTPUT_EXCEL}")

    print("\n✨ Comparison complete!")


if __name__ == "__main__":
    main()
