"""Rules for the review conditions — plain text in, no browser."""
import pytest

from app.review import CONDITIONS, Outcome, check_graduate

SENTENCE = "اجتاز/ت المتدرب/ة الاختبار الشامل وحصل/ت على معدل تراكمي (4.65) وتقدير (ممتاز)"
# Fixed text at the bottom of EVERY report, graduate or not.
PENDING = "تبقى للمتدرب الاختبار الشامل الذي يعتبر متطلب لإصدار شهادة الدبلوم"
FOOTER = "المعدل التراكمي يمثل النسبة الموزونة لدرجة الاختبار الشامل ومعدل المقررات."


def test_graduate_with_sentence_passes():
    result = check_graduate("خريج", f"السجل\n{SENTENCE}\n{FOOTER}")
    assert result.outcome is Outcome.PASSED
    assert result.reasons == ()


@pytest.mark.parametrize(
    "sentence",
    [
        "اجتاز/ت المتدرب/ة الاختبار الشامل",  # no GPA and no grade
        "اجتاز/ت المتدرب/ة الاختبار الشامل وحصل/ت على معدل تراكمي (2.1) وتقدير (مقبول)",
        "اجتاز المتدرب الاختبار الشامل",
        "اجتازت المتدربة الإختبار الشامل",
        "اجتاز / ت  المتدرب / ة\n الاختبار   الشامل",
        "اجتــاز/ت المتدرب/ه الاختبار الشامل",
    ],
)
def test_sentence_variants_pass(sentence):
    assert check_graduate("خريج", sentence).outcome is Outcome.PASSED


def test_other_status_fails_with_one_reason():
    result = check_graduate("مستمر", SENTENCE)
    assert result.outcome is Outcome.FAILED
    assert len(result.reasons) == 1
    assert "مستمر" in result.reasons[0]


def test_footer_text_is_not_the_sentence():
    result = check_graduate("خريج", FOOTER)
    assert result.outcome is Outcome.FAILED
    assert len(result.reasons) == 1


@pytest.mark.parametrize("sentence", [PENDING, "تبقى للمتدربة الإختبار الشامل", "تبقى للمتدرب/ة الاختبار الشامل"])
def test_graduate_with_exam_left_gets_its_own_outcome(sentence):
    result = check_graduate("خريج", f"{sentence}\n{FOOTER}")
    assert result.outcome is Outcome.EXAM_PENDING
    assert result.outcome.value == "متبقي الاختبار الشامل"
    assert len(result.reasons) == 1


def test_other_status_with_exam_left_still_fails():
    result = check_graduate("مستمر", PENDING)
    assert result.outcome is Outcome.FAILED
    assert len(result.reasons) == 2


def test_negated_sentence_does_not_pass():
    result = check_graduate("خريج", "لم يجتاز المتدرب الاختبار الشامل")
    assert result.outcome is Outcome.FAILED


def test_both_checks_failed_gives_two_reasons():
    result = check_graduate("مستمر", FOOTER)
    assert result.outcome is Outcome.FAILED
    assert len(result.reasons) == 2


@pytest.mark.parametrize("status", ["غير خريج", "متوقع تخرجه"])
def test_status_must_match_exactly(status):
    assert check_graduate(status, SENTENCE).outcome is Outcome.FAILED


@pytest.mark.parametrize("status, text", [("", SENTENCE), (None, SENTENCE), ("خريج", None), ("مطوي قيده", None)])
def test_unreadable_report_is_not_checked(status, text):
    result = check_graduate(status, text)
    assert result.outcome is Outcome.NOT_CHECKED
    assert result.reasons


def test_condition_list_order_and_only_graduate_enabled():
    labels = [c.label for c in CONDITIONS.values()]
    assert labels == [
        "المستوى الأول", "المستوى الثاني", "المستوى الثالث", "المستوى الرابع",
        "المستوى الخامس", "المستوى السادس", "المستوى السابع", "المستوى الثامن",
        "تدريب (1)", "تدريب (2)", "خريج",
    ]
    assert [c.key for c in CONDITIONS.values() if c.enabled] == ["graduate"]
