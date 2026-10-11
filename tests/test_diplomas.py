"""Unit tests for the diploma registry — no browser required."""
import pytest

from app.diplomas import DIPLOMAS, list_diplomas, resolve_diploma


def test_registry_has_ten_diplomas():
    assert len(DIPLOMAS) == 10


def test_slugs_and_plans_are_unique():
    slugs = [d.slug for d in DIPLOMAS.values()]
    assert len(set(slugs)) == len(slugs)


@pytest.mark.parametrize(
    "value, plan",
    [
        ("911", "911"),
        (911, "911"),
        ("إدارة السلامة", "911"),
        ("إدارة السلامة (911)", "911"),
        ("92198", "92198"),
        ("الأمن السيبراني", "907"),
    ],
)
def test_resolve_by_plan_or_name(value, plan):
    resolved = resolve_diploma(value)
    assert resolved is not None
    assert resolved.plan == plan


def test_plan_aliases_are_unique_across_diplomas():
    plans = [p for d in DIPLOMAS.values() for p in d.plans]
    assert len(set(plans)) == len(plans)


@pytest.mark.parametrize("value", ["942", "99305", "القانون (942)"])
def test_law_resolves_from_either_plan_number(value):
    resolved = resolve_diploma(value)
    assert resolved is not None
    assert resolved.plan == "99305"
    assert resolved.plans == ("99305", "942")


def test_specific_name_wins_over_substring():
    # "التقنية الإدارية تخصص الإدارة المكتبية" (368) contains
    # "الإدارة المكتبية" (908); the longer, more specific name must win.
    resolved = resolve_diploma("التقنية الإدارية تخصص الإدارة المكتبية")
    assert resolved is not None
    assert resolved.plan == "368"


@pytest.mark.parametrize(
    "value, plan",
    [
        # Real-world spellings (hamza variants, extra spaces, دبلوم prefix)
        ("دبلوم إدارة الأعمال", "909"),
        ("دبلوم  إدارة الموارد البشرية", "498"),  # shorthand for the 498 long name
        ("دبلوم الادارة المكتبية", "908"),         # الادارة without hamza
        ("دبلوم الأمن السيبراني", "907"),
        ("دبلوم إدارة التمريض", "86209"),
        ("دبلوم إدارة المستشفيات و الخدمات الصحية", "1081"),  # spaced "و"
        ("دبلوم القانون", "99305"),
    ],
)
def test_resolve_spelling_variants(value, plan):
    resolved = resolve_diploma(value)
    assert resolved is not None
    assert resolved.plan == plan


def test_ambiguous_shorthand_returns_none():
    # "الإدارة" alone appears in several names — must not guess.
    assert resolve_diploma("الإدارة") is None


@pytest.mark.parametrize("value", ["", "unknown", "999999", None, 123, "دبلوم"])
def test_unknown_values_return_none(value):
    assert resolve_diploma(value) is None


def test_list_diplomas_matches_registry():
    assert list_diplomas() == list(DIPLOMAS.values())
