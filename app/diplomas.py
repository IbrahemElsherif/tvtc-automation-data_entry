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
    # Other plan numbers the record row can show for this diploma. Most
    # diplomas have none; القانون shows 942 on our institute's rows.
    aliases: tuple[str, ...] = ()

    @property
    def plans(self) -> tuple[str, ...]:
        """Every plan number that identifies this diploma on a record row."""
        return (self.plan, *self.aliases)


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
        Diploma("99305", "القانون", "law", aliases=("942",)),
        Diploma("1081", "إدارة المستشفيات والخدمات الصحية", "hospital_admin"),
        Diploma("908", "الإدارة المكتبية", "office_admin"),
        Diploma("909", "إدارة الأعمال", "business_admin"),
        Diploma("498", "التقنية الإدارية تخصص إدارة الموارد البشرية", "hr_tech"),
        Diploma("907", "الأمن السيبراني", "cybersecurity"),
    ]
}

# Every plan number (main + aliases) -> its diploma.
_BY_PLAN: dict[str, Diploma] = {p: d for d in DIPLOMAS.values() for p in d.plans}


_ALEF_VARIANTS = re.compile(r"[أإآ]")
_WHITESPACE = re.compile(r"\s+")
_DIPLOMA_PREFIX = "دبلوم"


def _normalize(text: str) -> str:
    """Fold Arabic spelling variants: unify hamza alef forms (أ/إ/آ → ا) and
    drop all whitespace, so e.g. ``الادارة المكتبية`` matches ``الإدارة المكتبية``
    and ``و الخدمات`` matches ``والخدمات``."""
    return _WHITESPACE.sub("", _ALEF_VARIANTS.sub("ا", text))


def resolve_diploma(value: object) -> Diploma | None:
    """Resolve a plan number or Arabic name to a :class:`Diploma`.

    Accepts a plan number (``911`` / ``"911"`` / ``"إدارة السلامة (911)"``) or an
    Arabic name (``"إدارة السلامة"``), tolerating hamza/whitespace spelling
    variants and a ``دبلوم`` prefix. Returns ``None`` if unrecognised.
    """
    text = str(value).strip()
    # 1) A known plan number appearing anywhere in the text wins (unambiguous).
    for num in re.findall(r"\d+", text):
        if num in _BY_PLAN:
            return _BY_PLAN[num]
    norm = _normalize(text)
    if not norm:
        return None
    # 2) A registry name contained in the input (specific names listed first).
    for diploma in DIPLOMAS.values():
        if _normalize(diploma.name) in norm:
            return diploma
    # 3) The input contained in exactly one registry name — accepts shorthands
    #    like "إدارة الموارد البشرية" for plan 498; ambiguous shorthands stay None.
    candidate = norm.removeprefix(_DIPLOMA_PREFIX)
    if candidate:
        matches = [d for d in DIPLOMAS.values() if candidate in _normalize(d.name)]
        if len(matches) == 1:
            return matches[0]
    return None


def list_diplomas() -> list[Diploma]:
    """Return all supported diplomas."""
    return list(DIPLOMAS.values())
