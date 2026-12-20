import calendar
from datetime import date

from visa_engine.models import CheckResult, Profile, Rule


def check_age(profile: Profile, rule: Rule) -> CheckResult:
    """Pass if the person is within the age limit, or within the exception limit."""
    if profile.age <= rule.value:
        return CheckResult(rule_id=rule.rule_id, passed=True,
                           reason=f"Age {profile.age} is {rule.operator} {rule.value}.")

    for exception in rule.exceptions:
        matches = [label for label in exception["applies_if_any"] if label in profile.exceptions_claimed]
        if matches and profile.age < exception["value"]:
            return CheckResult(rule_id=rule.rule_id, passed=True,
                               reason=f"Age {profile.age} is over {rule.value} but under "
                                      f"{exception['value']}, and the exception applies: {matches[0]}.")

    return CheckResult(rule_id=rule.rule_id, passed=False,
                       reason=f"Age {profile.age} is over {rule.value} and no exception applies.")


def months_before(day: date, months: int) -> date:
    """The date this many months earlier. A missing day moves to the month's last day."""
    index = day.year * 12 + (day.month - 1) - months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def check_completion_timing(profile: Profile, rule: Rule) -> CheckResult:
    """Pass if the course was completed in the last N months before the application."""
    if profile.course_completion_date is None or profile.application_date is None:
        return CheckResult(rule_id=rule.rule_id, passed=False,
                           reason="The course completion date and application date are both needed.")

    done, applied = profile.course_completion_date, profile.application_date
    earliest = months_before(applied, rule.value)
    if done > applied:
        return CheckResult(rule_id=rule.rule_id, passed=False,
                           reason=f"The course ends on {done}, after the application date {applied}.")
    if done < earliest:
        return CheckResult(rule_id=rule.rule_id, passed=False,
                           reason=f"The course ended on {done}. It must be on or after {earliest} "
                                  f"({rule.value} months before {applied}).")
    return CheckResult(rule_id=rule.rule_id, passed=True,
                       reason=f"The course ended on {done}, within {rule.value} months before {applied}.")


def result(rule: Rule, passed: bool, reason: str) -> CheckResult:
    return CheckResult(rule_id=rule.rule_id, passed=passed, reason=reason)


def make_minimum_check(field: str, label: str):
    """Build a check: the profile field must be at least the rule's value."""

    def check(profile: Profile, rule: Rule) -> CheckResult:
        have = getattr(profile, field)
        if have is None:
            return result(rule, False, f"We need your {label} to check this.")
        if have >= rule.value:
            return result(rule, True, f"Your {label} is {have}, which meets the minimum of {rule.value}.")
        return result(rule, False, f"Your {label} is {have}, below the minimum of {rule.value}.")

    return check


check_study_months = make_minimum_check("study_months", "study time in calendar months")
check_study_years = make_minimum_check("study_academic_years", "study time in academic years")
check_regional_years = make_minimum_check("regional_years", "years living in a designated regional area")


def check_skills_assessment(profile: Profile, rule: Rule) -> CheckResult:
    """The assessment was issued in the last N years and has not expired."""
    applied, issued, expiry = profile.application_date, profile.skills_assessment_date, profile.skills_assessment_expiry
    if applied is None or issued is None:
        return result(rule, False, "The application date and skills assessment date are both needed.")
    earliest = months_before(applied, rule.value * 12)
    if issued < earliest:
        return result(rule, False, f"The assessment was issued on {issued}. It must be on or after {earliest}.")
    if issued > applied:
        return result(rule, False, f"The assessment date {issued} is after the application date {applied}.")
    if expiry is not None and expiry < applied:
        return result(rule, False, f"The assessment expired on {expiry}, before the application date {applied}.")
    return result(rule, True, f"The assessment was issued on {issued}, within {rule.value} years of {applied}, and has not expired.")


def make_yes_check(field: str, yes: str, no: str):
    """Build a check: the person must have answered yes. No answer does not pass."""

    def check(profile: Profile, rule: Rule) -> CheckResult:
        passed = getattr(profile, field) is True
        return result(rule, passed, yes if passed else no)

    return check


check_australian_study = make_yes_check(
    "studied_in_australia", "You studied in Australia.",
    "Your qualification must be from a CRICOS-registered course in Australia.")
check_first_485 = make_yes_check(
    "holds_first_485", "You hold a first 485 that allows a second one.",
    "You must hold your first 485, granted in the Post-Higher Education Work or Post-Study Work stream.")


def check_regional_study(profile: Profile, rule: Rule) -> CheckResult:
    """The study behind the first 485 was at a regional campus in Australia."""
    passed = profile.studied_in_australia and profile.first_485_campus_regional is True
    return result(rule, passed, "You studied at a campus in a designated regional area." if passed else
                  "The study for your first 485 must be at an Australian campus in a designated regional area.")


def check_english(profile: Profile, rule: Rule) -> CheckResult:
    """The person's English test against that test's minimum scores.

    Passport exemptions and the Hong Kong / BNO lower scores come from the rule's exceptions.
    """
    claimed = profile.exceptions_claimed
    needed_by_test = rule.value
    for exception in rule.exceptions:
        matches = [label for label in exception["applies_if_any"] if label in claimed]
        if not matches:
            continue
        if exception.get("exempt"):
            return result(rule, True, f"No English test is needed: {matches[0]}.")
        needed_by_test = exception["value"]

    test = profile.english_test
    if test is None:
        return result(rule, False, "We need your English test name and scores to check this.")
    if test in rule.conditions["not_accepted_tests"]:
        return result(rule, False, f"{test} is not accepted for this visa.")
    if test not in needed_by_test:
        return result(rule, False, f"'{test}' is not an accepted test. Accepted: {', '.join(needed_by_test)}.")
    if profile.english_test_date is None or profile.application_date is None:
        return result(rule, False, "The test date and application date are both needed.")

    since = date.fromisoformat(rule.conditions["test_taken_on_or_after"])
    months = rule.conditions["test_taken_within_months_before_applying"]
    earliest = months_before(profile.application_date, months)
    if profile.english_test_date < since:
        return result(rule, False, f"The test was taken on {profile.english_test_date}. These scores apply to tests on or after {since}.")
    if profile.english_test_date < earliest or profile.english_test_date > profile.application_date:
        return result(rule, False, f"The test must be taken in the {months} months before applying (on or after {earliest}).")

    low = [f"{skill} {profile.english_scores.get(skill)} (needs {score:g})"
           for skill, score in needed_by_test[test].items()
           if profile.english_scores.get(skill) is None or profile.english_scores[skill] < score]
    if low:
        return result(rule, False, f"{test} scores too low or missing: " + ", ".join(low) + ".")
    return result(rule, True, f"All {test} scores meet the minimum.")


CHECKS = {
    "age": check_age,
    "months_since_course_completion": check_completion_timing,
    "study_calendar_months": check_study_months,
    "study_academic_years": check_study_years,
    "english_language_test": check_english,
    "skills_assessment_validity_years": check_skills_assessment,
    "years_lived_in_designated_regional_area": check_regional_years,
    "studied_in_australia": check_australian_study,
    "holds_first_485": check_first_485,
    "first_485_study_was_regional": check_regional_study,
}


def run_checks(profile: Profile, stream: str, rules: list[Rule]) -> list[CheckResult]:
    """Run every approved rule for one stream. A rule with no check function fails loudly."""
    results = []
    for rule in rules:
        if rule.stream != stream:
            continue
        check = CHECKS.get(rule.check)
        if check is None:
            results.append(result(rule, False, f"No check is written yet for '{rule.check}'."))
        else:
            results.append(check(profile, rule))
    return results
