from visa_engine.checks import run_checks
from visa_engine.models import Profile, Rule, VisaResult


def assess(profile: Profile, rules: list[Rule]) -> list[VisaResult]:
    """One result per stream found in the rules. Eligible only if every check passes."""
    answers = []
    for visa, stream in dict.fromkeys((r.visa, r.stream) for r in rules):
        results = run_checks(profile, stream, rules)
        answers.append(VisaResult(visa=visa, stream=stream,
                                  eligible=all(r.passed for r in results), results=results))
    return answers
