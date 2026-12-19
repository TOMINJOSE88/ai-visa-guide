"""Checks and the points calculator for the Skilled Independent visa (subclass 189, points-tested).

The numbers come from gold/189_rules.json. The person tells us their English level, whether their
occupation is on the list and how many years of skilled work count: we do not verify those.
"""
from datetime import date
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from visa_engine.checks import months_before, result
from visa_engine.models import CheckResult, Rule, VisaResult
from visa_engine.rules import load_rules

RULES_FILE = Path(__file__).resolve().parent.parent / "gold" / "189_rules.json"

NOT_CHECKED = ["Whether you will be invited: people are ranked, and 65 points does not guarantee it",
               "Whether your work and study claims will be accepted", "Health requirement", "Character requirement",
               "Your visa history and any debt to the Australian Government", "Australian values statement"]


class SkilledProfile(BaseModel):
    age: int = Field(ge=16, le=100)
    invitation_date: date  # the date to assess at; today for someone not yet invited
    in_australia: bool
    visa_held: Literal["substantive", "bridging_abc", "other"] | None = None  # only when in Australia
    provisional_visa: str | None = None  # "491" or "494" if held now or last
    provisional_years: float = Field(0, ge=0)
    has_skills_assessment: bool = False
    skills_assessment_date: date | None = None
    skills_assessment_expiry: date | None = None
    occupation_on_list: bool = False
    english_level: Literal["below", "competent", "proficient", "superior"]
    overseas_years: float = Field(0, ge=0, le=10)  # skilled work in the last 10 years
    australian_years: float = Field(0, ge=0, le=10)
    qualification: Literal["doctorate", "bachelor", "diploma", "recognised"] | None = None  # the highest one
    specialist_education: bool = False
    australian_study: bool = False
    professional_year: bool = False
    community_language: bool = False
    regional_study: bool = False
    partner: Literal["single_or_citizen", "skilled", "competent_english", "neither"]

    @model_validator(mode="after")
    def work_years_are_possible(self):
        most = min(10, self.age - 15)
        if self.overseas_years + self.australian_years > most:
            raise ValueError(f"At age {self.age}, work in and outside Australia cannot add up to more than {most} years.")
        return self


def in_band(amount: float, bands: list) -> int:
    for lower, upper, points in bands:
        if amount >= lower and (upper is None or amount < upper):
            return points
    return 0


def points_breakdown(profile: SkilledProfile, rule: Rule) -> dict[str, int]:
    v = rule.value
    work = in_band(profile.overseas_years, v["overseas_work"]) + in_band(profile.australian_years, v["australian_work"])
    extra = lambda claimed, key: v[key] if claimed else 0
    return {
        "Age": in_band(profile.age, v["age"]),
        "English": v["english"].get(profile.english_level, 0),
        "Skilled work": min(work, v["work_cap"]),
        "Highest qualification": v["qualification"].get(profile.qualification, 0),
        "Specialist education": extra(profile.specialist_education, "specialist_education"),
        "Australian study": extra(profile.australian_study, "australian_study"),
        "Professional Year": extra(profile.professional_year, "professional_year"),
        "Community language": extra(profile.community_language, "community_language"),
        "Regional study": extra(profile.regional_study, "regional_study"),
        "Partner": v["partner"][profile.partner],
    }


def check_points(profile: SkilledProfile, rule: Rule) -> CheckResult:
    parts = points_breakdown(profile, rule)
    total, needed = sum(parts.values()), rule.value["pass_mark"]
    detail = ", ".join(f"{name} {points}" for name, points in parts.items() if points)
    text = f"You may have {total} points ({detail}). "
    if total >= needed:
        return result(rule, True, text + f"The minimum is {needed}.")
    return result(rule, False, text + f"You need at least {needed}, so you are {needed - total} short.")


def check_age(profile: SkilledProfile, rule: Rule) -> CheckResult:
    if profile.age < rule.value:
        return result(rule, True, f"Age {profile.age} is under {rule.value}.")
    return result(rule, False, f"You must be under {rule.value} when you are invited.")


def check_visa_held(profile: SkilledProfile, rule: Rule) -> CheckResult:
    if profile.provisional_visa in rule.value["provisional_visas"]:
        years = rule.value["provisional_years"]
        if profile.provisional_years < years:
            return result(rule, False, f"With subclass {profile.provisional_visa} you must have held it for "
                                       f"at least {years} years.")
    if not profile.in_australia:
        return result(rule, True, "You are outside Australia.")
    if profile.visa_held in ("substantive", "bridging_abc"):
        return result(rule, True, "You hold a visa that allows you to apply in Australia.")
    return result(rule, False, "In Australia you need a substantive visa or a Bridging A, B or C visa.")


def check_skills_assessment(profile: SkilledProfile, rule: Rule) -> CheckResult:
    issued, expiry, at = profile.skills_assessment_date, profile.skills_assessment_expiry, profile.invitation_date
    if not profile.has_skills_assessment or issued is None:
        return result(rule, False, "You need a suitable skills assessment for your occupation.")
    earliest = months_before(at, rule.value * 12)
    if not earliest <= issued <= at:
        return result(rule, False, f"The assessment must be dated between {earliest} and {at}.")
    if expiry is not None and expiry < at:
        return result(rule, False, f"The assessment expired on {expiry}.")
    return result(rule, True, f"Your assessment from {issued} is within {rule.value} years.")


def check_english(profile: SkilledProfile, rule: Rule) -> CheckResult:
    if profile.english_level == "below":
        return result(rule, False, "You need at least competent English.")
    return result(rule, True, f"You told us your English is {profile.english_level}.")


def check_occupation(profile: SkilledProfile, rule: Rule) -> CheckResult:
    if profile.occupation_on_list:
        return result(rule, True, "You told us your occupation is on the eligible list.")
    return result(rule, False, "Your occupation must be on the eligible skilled occupation list.")


CHECKS = {
    "skilled_age": check_age,
    "skilled_visa_held": check_visa_held,
    "skilled_skills_assessment": check_skills_assessment,
    "skilled_english": check_english,
    "skilled_occupation": check_occupation,
    "skilled_points": check_points,
}


def assess_skilled(profile: SkilledProfile, rules: list[Rule] | None = None) -> VisaResult:
    """Run the approved rules. With no approved rules nobody is called eligible."""
    rules = load_rules(RULES_FILE) if rules is None else rules
    results = [CHECKS[rule.check](profile, rule) for rule in rules]
    return VisaResult(visa="189", stream="points-tested",
                      eligible=bool(results) and all(r.passed for r in results), results=results)
