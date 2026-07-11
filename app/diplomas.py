"""Diploma registry and lookup.

The TVTC record row shows a program as ``<name> (<plan>)`` — e.g.
``إدارة السلامة (911)`` — so the plan number (رقم الخطة) uniquely and
language-independently identifies a diploma. Callers may pass either the plan
number or the Arabic name; :func:`resolve_diploma` normalises both.
"""
from __future__ import annotations

import re
from typing import NamedTuple


class Diploma(NamedTuple):
    """A supported diploma."""

    plan: str   # رقم الخطة, e.g. "911"
    name: str   # Arabic program name
    slug: str   # Latin slug, used to name the output folder


# Keyed by plan number. Order matters for name matching: a longer, more specific
# name (e.g. 368) is listed before a name it contains (e.g. 908) so the specific
# one wins. resolve_diploma() prefers plan-number matches anyway.
DIPLOMAS: dict[str, Diploma] = {
    d.plan: d
    for d in [
        Diploma("911", "إدارة السلامة", "safety"),
        Diploma("86209", "إدارة التمريض", "nursing"),
        Diploma("92198", "الذكاء الاصطناعي", "ai"),
        Diploma("368", "التقنية الإدارية تخصص الإدارة المكتبية", "office_admin_tech"),
        Diploma("942", "القانون", "law"),
        Diploma("1081", "إدارة المستشفيات والخدمات الصحية", "hospital_admin"),
        Diploma("908", "الإدارة المكتبية", "office_admin"),
        Diploma("909", "إدارة الأعمال", "business_admin"),
        Diploma("498", "التقنية الإدارية تخصص إدارة الموارد البشرية", "hr_tech"),
        Diploma("907", "الأمن السيبراني", "cybersecurity"),
    ]
}


def resolve_diploma(value: object) -> Diploma | None:
    """Resolve a plan number or Arabic name to a :class:`Diploma`.

    Accepts a plan number (``911`` / ``"911"`` / ``"إدارة السلامة (911)"``) or an
    Arabic name (``"إدارة السلامة"``). Returns ``None`` if unrecognised.
    """
    text = str(value).strip()
    # 1) A known plan number appearing anywhere in the text wins (unambiguous).
    for num in re.findall(r"\d+", text):
        if num in DIPLOMAS:
            return DIPLOMAS[num]
    # 2) Otherwise match the Arabic program name (longest/most specific first).
    for diploma in DIPLOMAS.values():
        if diploma.name and diploma.name in text:
            return diploma
    return None


def list_diplomas() -> list[Diploma]:
    """Return all supported diplomas."""
    return list(DIPLOMAS.values())
