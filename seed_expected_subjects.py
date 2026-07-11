"""
seed_expected_subjects.py -- (re)generate files/criteria/expected_subjects.xlsx
from the diploma 911 (إدارة السلامة) training record (report.pdf).

Tables are mapped to levels by their order in the report (table 1 -> level 1,
... table 7 -> level 7); the report's 3rd table is the summer term
(الفصل الصيفي). Run this whenever the expected curriculum changes:

    python seed_expected_subjects.py
"""
import os
import pandas as pd

# (level, course_code, course_name) -- code is "<number> <abbrev>" as on the report.
ROWS = [
    # level 1 -- النصف المجزأ الأول للفصل التدريبي الثاني
    (1, "101 حاسب", "مقدمة تطبيقات الحاسب"),
    (1, "101 انجل", "لغة إنجليزية (1)"),
    (1, "111 سلام", "مقدمة في السلامة والصحة المهنية"),
    # level 2 -- النصف المجزأ الثاني للفصل التدريبي الثاني
    (2, "101 رياض", "الرياضيات"),
    (2, "101 مهني", "التوجيه المهني والتميز"),
    (2, "100 سالم", "تشريعات السلامة والصحة المهنية"),
    # level 3 -- الفصل الصيفي
    (3, "101 سالم", "مقدمة في أنظمة و لوائح السلامة"),
    (3, "102 حاسب", "تطبيقات الحاسب المتقدمة"),
    (3, "102 سالم", "إدارة السلامة الصناعية"),
    (3, "209 سالم", "متطلبات السلامة في المنشآت"),
    # level 4 -- النصف المجزأ الأول للفصل التدريبي الأول
    (4, "102 انجل", "لغة إنجليزية (2)"),
    (4, "101 إحصا", "مقدمة في الإحصاء"),
    (4, "105 سالم", "كتابة تقارير السلامة"),
    (4, "171 سلام", "نظام إدارة السلامة والصحة المهنية"),
    # level 5 -- النصف المجزأ الثاني للفصل التدريبي الأول
    (5, "104 سالم", "تحليل المخاطر"),
    (5, "222 سلام", "سلامة بيئة العمل"),
    (5, "103 انجل", "لغة إنجليزية (3)"),
    (5, "101 اسلم", "الدراسات الإسلامية"),
    # level 6 -- النصف المجزأ الأول للفصل التدريبي الثاني
    (6, "101 ماهر", "مهارات التعلم"),
    (6, "101 عربي", "كتابة فنية"),
    (6, "106 سالم", "إدارة الأزمات والمخاطر"),
    (6, "210 سالم", "إعداد تقارير السلامة باللغة الانجليزية"),
    # level 7 -- النصف المجزأ الثاني للفصل التدريبي الثاني
    (7, "101 اسلك", "السلوك الوظيفي ومهارات الاتصال"),
    (7, "214 سالم", "أنظمة مكافحة الحرائق"),
    (7, "231 سلام", "الصحة المهنية"),
    (7, "212 توصل", "مهارات التواصل الإعلامي"),
    # level 8 -- الفصل الصيفي 

    (8, "274 سلام", "التفتيش الميداني"),
    (8, "253 سلام", "الإخلاء والإسعافات الأولية"),
    (8, "222 سالم", "مشروع"),
]

OUT = os.path.join("files", "criteria", "expected_subjects.xlsx")


def main():
    df = pd.DataFrame(ROWS, columns=["level", "course_code", "course_name"])
    df["min_score"] = pd.NA  # optional per-course override; blank = use MIN_SCORE
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_excel(OUT, index=False)
    print(f"Wrote {len(df)} rows to {OUT}")
    print(df.groupby("level").size().rename("subjects").to_string())


if __name__ == "__main__":
    main()
