from datetime import date

from visa_engine.rules import load_rules
from visa_engine.skilled import CHECKS, RULES_FILE, SkilledProfile, assess_skilled, points_breakdown

RULES = load_rules(RULES_FILE, only_approved=False)
POINTS = next(r for r in RULES if r.check == "skilled_points")


def person(**changes) -> SkilledProfile:
    base = dict(age=28, invitation_date=date(2026, 12, 19), in_australia=False, has_skills_assessment=True,
                skills_assessment_date=date(2026, 1, 1), occupation_on_list=True, english_level="proficient",
                overseas_years=3, qualification="bachelor", partner="single_or_citizen")
    return SkilledProfile(**(base | changes))


def total(**changes) -> int:
    return sum(points_breakdown(person(**changes), POINTS).values())


def failed(**changes) -> list[str]:
    return [r.rule_id for r in assess_skilled(person(**changes), RULES).failed]


def test_every_rule_has_a_check():
    assert {r.check for r in RULES} == set(CHECKS)


def test_points_add_up():
    assert total() == 30 + 10 + 5 + 15 + 10
    assert failed() == []


def test_age_bands_change_at_the_boundaries():
    ages = [17, 18, 24, 25, 32, 33, 39, 40, 44, 45]
    assert [points_breakdown(person(age=a, overseas_years=0), POINTS)["Age"] for a in ages] == [0, 25, 25, 30, 30, 25, 25, 15, 15, 0]


def test_work_points_are_capped_at_twenty():
    assert points_breakdown(person(overseas_years=5, australian_years=5), POINTS)["Skilled work"] == 20


def test_one_point_below_the_pass_mark_fails():
    short = dict(english_level="competent", overseas_years=0)
    assert total(**short) == 55
    assert failed(**short) == ["189-points"]


def test_age_occupation_english_and_assessment_can_each_fail():
    assert "189-age" in failed(age=45)
    assert failed(occupation_on_list=False) == ["189-occupation"]
    assert "189-english" in failed(english_level="below")
    assert failed(skills_assessment_date=date(2023, 12, 18)) == ["189-skills-assessment"]


def test_visa_conditions():
    assert failed(in_australia=True, visa_held="other") == ["189-visa-held"]
    assert failed(in_australia=True, visa_held="bridging_abc") == []
    assert failed(provisional_visa="491", provisional_years=2) == ["189-visa-held"]


def test_no_approved_rules_means_not_eligible():
    assert assess_skilled(person(), []).eligible is False
