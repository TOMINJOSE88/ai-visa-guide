from datetime import date

import pytest

from visa_engine.checks import months_before, run_checks
from visa_engine.models import Profile
from visa_engine.rules import load_rules

PHE = "post-higher-education-work"
PVEW = "post-vocational-education-work"
SPHE = "second-post-higher-education-work"
UK = "citizen with a valid United Kingdom passport"
HK = "holds a Hong Kong passport"
DOCTORAL = "completed a doctoral degree"


@pytest.fixture(scope="module")
def rules():
    return load_rules()


def make_profile(**changes) -> Profile:
    """A person who passes every check. Each test changes one thing."""
    data = dict(
        age=26, passport_country="India", studied_in_australia=True,
        study_months=24, study_academic_years=2,
        course_completion_date=date(2026, 10, 1), application_date=date(2026, 12, 7),
        english_test="IELTS Academic", english_test_date=date(2026, 9, 1),
        english_scores=dict(overall=7, listening=6, reading=6, writing=6, speaking=6),
        skills_assessment_date=date(2025, 6, 1), regional_years=2.5,
        holds_first_485=True, first_485_campus_regional=True,
    )
    data.update(changes)
    return Profile(**data)


def outcome(profile, stream, rules) -> dict:
    return {r.rule_id: r.passed for r in run_checks(profile, stream, rules)}


def test_good_profile_passes_every_stream(rules):
    for stream in (PHE, PVEW, SPHE):
        results = run_checks(make_profile(), stream, rules)
        assert results, stream
        assert all(r.passed for r in results), [r.reason for r in results if not r.passed]


def test_every_approved_rule_has_a_check(rules):
    for stream in (PHE, PVEW, SPHE):
        for r in run_checks(make_profile(), stream, rules):
            assert "No check is written yet" not in r.reason


# age
@pytest.mark.parametrize("age,claimed,expected", [
    (35, [], True),
    (36, [], False),
    (49, [DOCTORAL], True),
    (50, [DOCTORAL], False),
    (40, [HK], True),
    (40, ["not a real exception"], False),
])
def test_age(rules, age, claimed, expected):
    assert outcome(make_profile(age=age, exceptions_claimed=claimed), PHE, rules)["485-phe-age"] is expected


def test_vocational_age_ignores_the_doctoral_exception(rules):
    assert outcome(make_profile(age=40, exceptions_claimed=[DOCTORAL]), PVEW, rules)["485-pvew-age"] is False
    assert outcome(make_profile(age=40, exceptions_claimed=[HK]), PVEW, rules)["485-pvew-age"] is True


# completion timing
@pytest.mark.parametrize("done,expected", [
    (date(2026, 6, 7), True),    # exactly 6 months before
    (date(2026, 6, 6), False),   # one day too early
    (date(2026, 12, 7), True),   # same day as the application
    (date(2026, 12, 8), False),  # after the application
    (None, False),               # missing
])
def test_completion_timing(rules, done, expected):
    got = outcome(make_profile(course_completion_date=done), PHE, rules)
    assert got["485-phe-completion-timing"] is expected


def test_months_before_clamps_to_month_end():
    assert months_before(date(2026, 8, 31), 6) == date(2026, 2, 28)
    assert months_before(date(2026, 1, 15), 1) == date(2025, 12, 15)


# study
@pytest.mark.parametrize("months,expected", [(16, True), (15, False)])
def test_study_months(rules, months, expected):
    assert outcome(make_profile(study_months=months), PHE, rules)["485-phe-study-months"] is expected


@pytest.mark.parametrize("years,expected", [(2, True), (1.5, False), (None, False)])
def test_study_years(rules, years, expected):
    assert outcome(make_profile(study_academic_years=years), PHE, rules)["485-phe-study-years"] is expected


# English
def english(rules, **changes):
    return outcome(make_profile(**changes), PHE, rules)["485-phe-english"]


def scores(**changes):
    return {**dict(overall=6.5, listening=5.5, reading=5.5, writing=5.5, speaking=5.5), **changes}


def test_english_exact_minimum_passes(rules):
    assert english(rules, english_scores=scores()) is True


@pytest.mark.parametrize("low", [dict(overall=6.0), dict(reading=5.0), dict(speaking=5.0)])
def test_english_one_low_score_fails(rules, low):
    assert english(rules, english_scores=scores(**low)) is False


def test_english_missing_score_fails(rules):
    s = scores(); del s["writing"]
    assert english(rules, english_scores=s) is False


def test_english_exempt_passport_needs_no_test(rules):
    assert english(rules, english_test=None, english_scores={}, english_test_date=None, exceptions_claimed=[UK]) is True


def test_english_hong_kong_uses_lower_scores(rules):
    low = scores(overall=6.0, listening=5.0, reading=5.0, writing=5.0, speaking=5.0)
    assert english(rules, english_scores=low) is False
    assert english(rules, english_scores=low, exceptions_claimed=[HK]) is True


def test_english_test_date_rules(rules):
    assert english(rules, english_test_date=date(2025, 8, 6), application_date=date(2025, 12, 1)) is False  # before 7 Aug 2025
    assert english(rules, english_test_date=date(2025, 8, 7), application_date=date(2025, 12, 1)) is True
    assert english(rules, english_test_date=date(2025, 12, 6)) is False  # more than 12 months old


# (test, overall, listening, reading, writing, speaking) minimums for everyone
MINIMUMS = [
    ("CELPIP General", 8, 6, 6, 6, 6),
    ("IELTS General Training", 6.5, 5.5, 5.5, 5.5, 5.5),
    ("LANGUAGECERT Academic", 67, 49, 54, 56, 62),
    ("MET", 58, 53, 51, 51, 43),
    ("OET", 1310, 260, 280, 260, 310),
    ("PTE Academic", 55, 40, 42, 41, 39),
    ("TOEFL iBT", 81, 12, 12, 14, 17),
]
SKILL_NAMES = ["overall", "listening", "reading", "writing", "speaking"]


@pytest.mark.parametrize("row", MINIMUMS, ids=[m[0] for m in MINIMUMS])
def test_english_every_test_exact_minimum_passes_and_one_below_fails(rules, row):
    name, exact = row[0], dict(zip(SKILL_NAMES, row[1:]))
    assert english(rules, english_test=name, english_scores=exact) is True
    for skill in SKILL_NAMES:
        below = {**exact, skill: exact[skill] - 0.5}
        assert english(rules, english_test=name, english_scores=below) is False, (name, skill)


def test_english_hong_kong_uses_each_tests_lower_scores(rules):
    pte_hk = dict(overall=47, listening=33, reading=36, writing=29, speaking=24)
    assert english(rules, english_test="PTE Academic", english_scores=pte_hk) is False
    assert english(rules, english_test="PTE Academic", english_scores=pte_hk, exceptions_claimed=[HK]) is True


def test_english_c1_advanced_is_not_accepted(rules):
    assert english(rules, english_test="C1 Advanced", english_scores=scores(overall=200)) is False


def test_english_unknown_test_fails(rules):
    assert english(rules, english_test="Made Up Test") is False


# skills assessment and regional years
@pytest.mark.parametrize("issued,expiry,expected", [
    (date(2023, 12, 7), None, True),                  # exactly 3 years
    (date(2023, 12, 6), None, False),                 # a day too old
    (date(2026, 1, 1), date(2026, 12, 6), False),     # expired
    (date(2026, 1, 1), date(2026, 12, 7), True),
    (None, None, False),
])
def test_skills_assessment(rules, issued, expiry, expected):
    got = outcome(make_profile(skills_assessment_date=issued, skills_assessment_expiry=expiry), PVEW, rules)
    assert got["485-pvew-skills-assessment-age"] is expected


@pytest.mark.parametrize("years,expected", [(2, True), (1.9, False), (None, False)])
def test_regional_years(rules, years, expected):
    assert outcome(make_profile(regional_years=years), SPHE, rules)["485-sphe-regional-years"] is expected


def test_unapproved_rules_are_not_loaded(tmp_path):
    import json
    draft = json.loads(open("gold/485_rules.json", encoding="utf-8").read())[0]
    draft["verified_on"] = None
    path = tmp_path / "rules.json"
    path.write_text(json.dumps([draft]), encoding="utf-8")
    assert load_rules(path) == []
    assert len(load_rules(path, only_approved=False)) == 1


# Study in Australia and the first 485. Uses every rule, so it holds before and after approval.
def every_rule():
    return load_rules(only_approved=False)


def test_study_outside_australia_fails_every_stream():
    for stream in (PHE, PVEW, SPHE):
        results = run_checks(make_profile(studied_in_australia=False), stream, every_rule())
        assert not all(r.passed for r in results), stream


@pytest.mark.parametrize("held", [False, None])
def test_second_stream_needs_a_first_485(held):
    assert outcome(make_profile(holds_first_485=held), SPHE, every_rule())["485-sphe-first-485"] is False


@pytest.mark.parametrize("regional", [False, None])
def test_second_stream_needs_regional_study(regional):
    got = outcome(make_profile(first_485_campus_regional=regional), SPHE, every_rule())
    assert got["485-sphe-regional-study"] is False


def test_a_good_profile_still_passes_with_every_rule():
    for stream in (PHE, PVEW, SPHE):
        assert all(r.passed for r in run_checks(make_profile(), stream, every_rule())), stream
