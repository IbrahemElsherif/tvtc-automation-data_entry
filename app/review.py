"""Review conditions: decide whether a training record meets a requirement.

Each condition is a function of the record's status and its visible text, so the
rules are testable without a browser. To add a condition, write its check and set
it on the matching entry of ``CONDITIONS``.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum


class Outcome(StrEnum):
    """Review result for one student. The values are shown to staff."""

    PASSED = "مستوفي"
    EXAM_PENDING = "متبقي الاختبار الشامل"
    FAILED = "غير مستوفي"
    NOT_CHECKED = "تعذرت المراجعة"


@dataclass(frozen=True)
class CheckResult:
    outcome: Outcome
    reasons: tuple[str, ...] = ()


# (status, visible text) -> result. Either input is None if it was not readable.
Check = Callable[[str | None, str | None], CheckResult]


@dataclass(frozen=True)
class Condition:
    key: str
    label: str
    check: Check | None = None

    @property
    def enabled(self) -> bool:
        return self.check is not None


_MARKS = re.compile(r"[\u064B-\u0652\u0670\u0640]")  # harakat and tatweel
_ALEF_VARIANTS = re.compile(r"[أإآ]")


def _normalize(text: str) -> str:
    """Fold spelling variants and collapse whitespace."""
    text = _ALEF_VARIANTS.sub("ا", _MARKS.sub("", text)).replace("ة", "ه")
    return " ".join(text.split())


_GRADUATE_STATUSES = frozenset({"خريج", "خريجه"})

# Matches "اجتاز/ت المتدرب/ة الاختبار الشامل" in normalized text. It must start at
# اجتاز: the fixed footer of every report also contains "الاختبار الشامل".
_PASSED_EXAM = re.compile(
    r"(?<!\w)اجتاز(?: ?/ ?)?ت? المتدرب(?: ?/ ?)?ه? الاختبار الشامل(?!\w)"
)

# "تبقى للمتدرب الاختبار الشامل الذي يعتبر متطلب لإصدار شهادة الدبلوم"
_EXAM_PENDING = re.compile(
    r"(?<!\w)تبق[ىي] للمتدرب(?: ?/ ?)?ه? الاختبار الشامل(?!\w)"
)


def check_graduate(status: str | None, text: str | None) -> CheckResult:
    """خريج: the status is graduate AND the comprehensive exam is passed.

    A graduate whose report says the exam is still left gets EXAM_PENDING.

    The GPA and grade that follow in the sentence are deliberately ignored.
    """
    if not status or text is None:
        return CheckResult(Outcome.NOT_CHECKED, ("تعذرت قراءة بيانات السجل التدريبي",))

    page = _normalize(text)
    is_graduate = _normalize(status) in _GRADUATE_STATUSES
    exam_passed = _PASSED_EXAM.search(page) is not None
    exam_pending = not exam_passed and _EXAM_PENDING.search(page) is not None

    reasons = []
    if not is_graduate:
        reasons.append(f"حالة المتدرب ليست خريج: {status}")
    if exam_pending:
        reasons.append("متبقي له الاختبار الشامل لإصدار شهادة الدبلوم")
    elif not exam_passed:
        reasons.append("لا توجد في التقرير جملة اجتياز الاختبار الشامل")

    if is_graduate and exam_pending:
        return CheckResult(Outcome.EXAM_PENDING, tuple(reasons))
    return CheckResult(Outcome.FAILED if reasons else Outcome.PASSED, tuple(reasons))


_LEVELS = ("الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن")

# In display order. A condition without a check is shown as disabled.
CONDITIONS: dict[str, Condition] = {
    c.key: c
    for c in [
        *(Condition(f"level_{i}", f"المستوى {name}") for i, name in enumerate(_LEVELS, 1)),
        Condition("training_1", "تدريب (1)"),
        Condition("training_2", "تدريب (2)"),
        Condition("graduate", "خريج", check_graduate),
    ]
}
