import pytest
from datetime import date

from visa_engine.rules import load_rules
from visa_engine.student import CHECKS, RULES_FILE, StudentProfile, assess_student, money_needed

RULES = load_rules(RULES_FILE, only_approved=False)


def person(**changes) -> StudentProfile:
    base = dict(age=24, passport_country="India", application_date=date(2026, 12, 19), applying_from="outside",
                has_coe=True, has_oshc=True, english_test="IELTS Academic", english_test_date=date(2026, 6, 1),
                english_overall=6.5, course_fees=30000, funds=70000)
    return StudentProfile(**(base | changes))


def failed(**changes) -> list[str]:
    return [r.rule_id for r in assess_student(person(**changes), RULES).failed]


def test_every_rule_has_a_check():
    assert {r.check for r in RULES} == set(CHECKS)


def test_a_complete_application_passes():
    assert failed() == []


def test_money_adds_living_fees_and_travel():
    rule = next(r for r in RULES if r.check == "student_funds")
    assert sum(money_needed(person(), rule).values()) == 29710 + 30000 + 2000
    assert failed(funds=61710) == []
    assert failed(funds=61709) == ["500-money"]


def test_high_family_income_replaces_savings():
    assert failed(funds=0, family_annual_income=87856) == []
    assert failed(funds=0, family_annual_income=87855) == ["500-money"]


def test_english_minimum_drops_with_enough_elicos():
    assert failed(english_overall=5.0) == ["500-english"]
    assert failed(english_overall=5.0, elicos_weeks=20) == []


def test_older_results_use_the_older_table():
    old = dict(english_test="PTE Academic", english_test_date=date(2025, 3, 1))
    assert failed(english_overall=48, **old) == ["500-english"]
    assert failed(english_overall=50, **old) == []


def test_old_or_online_tests_fail():
    assert failed(english_test_date=date(2024, 12, 1)) == ["500-english"]
    assert failed(english_test_online=True) == ["500-english"]


def test_485_holders_cannot_apply_in_australia():
    assert failed(applying_from="australia", current_visa="485", funds=70000) == ["500-location"]


def test_family_needs_an_exemption():
    assert "500-family" in failed(has_partner=True, funds=200000)


def test_no_approved_rules_means_not_eligible():
    assert assess_student(person(), []).eligible is False


@pytest.mark.parametrize("family", [dict(age=5, has_partner=True), dict(age=17, children=1),
                                    dict(children=1, school_age_children=2), dict(school_age_children=1)])
def test_impossible_family_answers_are_refused(family):
    with pytest.raises(ValueError):
        person(**family)
