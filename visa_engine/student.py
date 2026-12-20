"""Checks for the student visa (subclass 500).

The numbers come from gold/500_rules.json. Things a person at the Department judges
(Genuine Student, character, health, visa history) are listed, never checked.
"""
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from visa_engine.checks import months_before, result
from visa_engine.models import CheckResult, Rule, VisaResult
from visa_engine.rules import load_rules

RULES_FILE = Path(__file__).resolve().parent.parent / "gold" / "500_rules.json"

NOT_CHECKED = ["Genuine Student requirement", "Character requirement", "Health requirement",
               "Your visa history and any debt to the Australian Government", "Australian values statement"]


class StudentProfile(BaseModel):
    age: int = Field(ge=5, le=100)
    passport_country: str
    application_date: date
    applying_from: Literal["outside", "australia"]
    current_visa: str | None = None  # subclass number, e.g. "485"
    school_year: int | None = None  # only for school students
    has_coe: bool = False
    has_welfare_arrangements: bool = False
    has_oshc: bool = False
    english_test: str | None = None
    english_test_date: date | None = None
    english_test_online: bool = False
    english_overall: float | None = None
    elicos_weeks: int = Field(0, ge=0)  # weeks of English course packaged with the main course
    has_partner: bool = False
    children: int = Field(0, ge=0)
    school_age_children: int = Field(0, ge=0)
    stay_months: int = Field(12, ge=1)
    course_fees: float = Field(0, ge=0)  # first 12 months, less anything already paid
    funds: float = Field(0, ge=0)
    family_annual_income: float | None = None  # parents' or partner's
    travel_from: Literal["elsewhere", "east_or_southern_africa", "west_africa"] = "elsewhere"
    returning_to_africa: bool = False
    exceptions_claimed: list[str] = []  # labels copied from the rules

    @model_validator(mode="after")
    def family_makes_sense(self):
        if self.age < 18 and (self.has_partner or self.children):
            raise ValueError("a partner or children can only be included from age 18")
        if self.school_age_children > self.children:
            raise ValueError("there cannot be more school-age children than children")
        return self


def claimed(profile: StudentProfile, rule: Rule) -> list[str]:
    """The rule's exception labels that this person says apply to them."""
    return [label for e in rule.exceptions for label in e["applies_if_any"] if label in profile.exceptions_claimed]


def check_enrolment(profile: StudentProfile, rule: Rule) -> CheckResult:
    if profile.has_coe:
        return result(rule, True, "You have a Confirmation of Enrolment.")
    if claimed(profile, rule):
        return result(rule, True, f"A CoE is not needed: {claimed(profile, rule)[0]}.")
    return result(rule, False, "A Confirmation of Enrolment is needed when you apply, or the application is invalid.")


def check_health_cover(profile: StudentProfile, rule: Rule) -> CheckResult:
    if profile.has_oshc:
        return result(rule, True, "You have Overseas Student Health Cover.")
    if claimed(profile, rule):
        return result(rule, True, f"OSHC is not needed: {claimed(profile, rule)[0]}.")
    return result(rule, False, "You need Overseas Student Health Cover (OSHC).")


def check_english(profile: StudentProfile, rule: Rule) -> CheckResult:
    if claimed(profile, rule):
        return result(rule, True, f"No English score is needed: {claimed(profile, rule)[0]}.")
    test, taken = profile.english_test, profile.english_test_date
    if test is None or taken is None or profile.english_overall is None:
        return result(rule, False, "We need your English test, its date and your overall score.")
    if profile.english_test_online:
        return result(rule, False, "Tests delivered entirely online or at home are not accepted.")
    months = rule.conditions["test_taken_within_months_before_applying"]
    earliest = months_before(profile.application_date, months)
    if not earliest <= taken <= profile.application_date:
        return result(rule, False, f"The test must be taken on or after {earliest} and before you apply.")

    current = taken >= date.fromisoformat(rule.conditions["current_from"])
    table = rule.value["current" if current else "earlier"]
    if test not in table:
        return result(rule, False, f"'{test}' has no table of minimum scores here.")
    tier = "elicos_20_weeks" if profile.elicos_weeks >= 20 else "elicos_10_weeks" if profile.elicos_weeks >= 10 else "none"
    needed = table[test].get(tier)
    if needed is None:
        return result(rule, False, f"We can't check {test} for your case. Older OET results need a B in each part, "
                                   f"and C1 Advanced is not accepted for courses packaged with ELICOS.")
    if profile.english_overall < needed:
        return result(rule, False, f"Your {test} score is {profile.english_overall:g}; you need at least {needed:g}.")
    return result(rule, True, f"Your {test} score of {profile.english_overall:g} meets the minimum of {needed:g}.")


def money_needed(profile: StudentProfile, rule: Rule) -> dict[str, float]:
    """What the page says you must have, line by line."""
    v = rule.value
    share = min(profile.stay_months, 12) / 12
    partners = int(profile.has_partner)
    living = (v["living_student"] + partners * v["living_partner"] + profile.children * v["living_child"]) * share
    if profile.applying_from == "australia":
        travel = v["travel_returning_to_africa" if profile.returning_to_africa else "travel_in_australia"]
    else:
        travel = v[f"travel_{profile.travel_from}"]
    return {"living costs": round(living), "course fees": round(profile.course_fees),
            "school fees": round(profile.school_age_children * v["school_child"] * share),
            "travel": travel * (1 + partners + profile.children)}


def check_money(profile: StudentProfile, rule: Rule) -> CheckResult:
    family = profile.has_partner or profile.children > 0
    parts = money_needed(profile, rule)
    total = sum(parts.values())
    breakdown = ", ".join(f"{name} AUD{amount:,}" for name, amount in parts.items() if amount)
    income_needed = rule.value["income_with_family" if family else "income_alone"]
    if profile.funds >= total:
        return result(rule, True, f"Your funds cover the AUD{total:,} needed ({breakdown}).")
    if profile.family_annual_income is not None and profile.family_annual_income >= income_needed:
        return result(rule, True, f"Your parents' or partner's income meets the AUD{income_needed:,} needed.")
    if claimed(profile, rule) and not family:
        return result(rule, True, f"Funds are shown another way: {claimed(profile, rule)[0]}.")
    return result(rule, False, f"You need AUD{total:,} ({breakdown}), or a parent or partner income of "
                               f"at least AUD{income_needed:,}. You told us AUD{profile.funds:,.0f}.")


def check_location(profile: StudentProfile, rule: Rule) -> CheckResult:
    if profile.applying_from == "outside":
        return result(rule, True, "You are applying from outside Australia.")
    if profile.current_visa in rule.value["blocked_visas"]:
        return result(rule, False, f"You can't apply for a student visa in Australia while you hold subclass "
                                   f"{profile.current_visa}. You would need to apply from outside Australia.")
    if claimed(profile, rule):
        return result(rule, True, f"You say this exemption applies: {claimed(profile, rule)[0]}")
    return result(rule, False, "To apply in Australia you need an eligible visa and one of the exemptions.")


def check_family(profile: StudentProfile, rule: Rule) -> CheckResult:
    if not profile.has_partner and profile.children == 0:
        return result(rule, True, "You are not including family members.")
    if claimed(profile, rule):
        return result(rule, True, f"You say this exemption applies: {claimed(profile, rule)[0]}")
    return result(rule, False, "You can't include a partner or children unless an exemption applies.")


def check_school_age(profile: StudentProfile, rule: Rule) -> CheckResult:
    if profile.school_year is None:
        return result(rule, True, "The age limits are only for school students.")
    if profile.age < rule.value["min_age"]:
        return result(rule, False, f"School students must be at least {rule.value['min_age']}.")
    limit = rule.value.get(f"year_{profile.school_year}_under")
    if limit is not None and profile.age >= limit:
        return result(rule, False, f"You must be under {limit} when you begin Year {profile.school_year}.")
    return result(rule, True, "Your age fits your school year.")


def check_welfare(profile: StudentProfile, rule: Rule) -> CheckResult:
    if profile.age >= rule.value:
        return result(rule, True, f"Welfare arrangements are only needed under {rule.value}.")
    if profile.has_welfare_arrangements:
        return result(rule, True, "You have welfare arrangements in place.")
    return result(rule, False, f"You are under {rule.value}, so you need welfare arrangements.")


CHECKS = {
    "confirmation_of_enrolment": check_enrolment,
    "student_english": check_english,
    "student_health_cover": check_health_cover,
    "student_funds": check_money,
    "student_apply_location": check_location,
    "student_family": check_family,
    "student_school_age": check_school_age,
    "student_welfare": check_welfare,
}


def assess_student(profile: StudentProfile, rules: list[Rule] | None = None) -> VisaResult:
    """Run the approved rules. With no approved rules nobody is called eligible."""
    rules = load_rules(RULES_FILE) if rules is None else rules
    results = [CHECKS[rule.check](profile, rule) for rule in rules]
    return VisaResult(visa="500", stream="student", eligible=bool(results) and all(r.passed for r in results),
                      results=results)
