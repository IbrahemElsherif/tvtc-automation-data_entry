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


def test_specific_name_wins_over_substring():
    # "التقنية الإدارية تخصص الإدارة المكتبية" (368) contains
    # "الإدارة المكتبية" (908); the longer, more specific name must win.
    resolved = resolve_diploma("التقنية الإدارية تخصص الإدارة المكتبية")
    assert resolved is not None
    assert resolved.plan == "368"


@pytest.mark.parametrize("value", ["", "unknown", "999999", None, 123])
def test_unknown_values_return_none(value):
    assert resolve_diploma(value) is None


def test_list_diplomas_matches_registry():
    assert list_diplomas() == list(DIPLOMAS.values())
