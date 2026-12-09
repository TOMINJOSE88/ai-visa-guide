"""Try the engine from the terminal.

    python -m visa_engine.cli                  # answer the questions
    python -m visa_engine.cli --profile me.json  # read the answers from a file
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from visa_engine.assess import assess
from visa_engine.models import Profile
from visa_engine.rules import load_rules


def ask(question: str, kind=str, optional: bool = False, default=None):
    """Ask until the answer is valid. An empty answer means 'skip' for optional questions."""
    while True:
        text = input(question + (" (Enter to skip)" if optional else "") + ": ").strip()
        if not text:
            if default is not None:
                return default
            if optional:
                return None
            continue
        try:
            if kind is bool:
                if text.lower() in ("y", "yes"):
                    return True
                if text.lower() in ("n", "no"):
                    return False
                raise ValueError
            if kind is date:
                return date.fromisoformat(text)
            return kind(text)
        except ValueError:
            print("  Please try again (dates look like 2026-12-31, yes/no for questions).")


def ask_profile(rules) -> Profile:
    data = {
        "age": ask("Your age", int),
        "passport_country": ask("Passport country"),
        "studied_in_australia": ask("Did you study in Australia? (yes/no)", bool),
        "application_date": ask("Date you will apply (YYYY-MM-DD)", date),
        "course_completion_date": ask("Course completion date (YYYY-MM-DD)", date, optional=True),
        "study_months": ask("Calendar months of study", int),
        "study_academic_years": ask("Academic years of study", float, optional=True),
        "english_test": ask("English test name (e.g. IELTS Academic, PTE Academic)", optional=True),
    }
    if data["english_test"]:
        data["english_test_date"] = ask("English test date (YYYY-MM-DD)", date)
        data["english_scores"] = {skill: ask(f"  {skill} score", float)
                                  for skill in ("overall", "listening", "reading", "writing", "speaking")}
    data["skills_assessment_date"] = ask("Skills assessment date (YYYY-MM-DD)", date, optional=True)
    if data["skills_assessment_date"]:
        data["skills_assessment_expiry"] = ask("Skills assessment expiry date (YYYY-MM-DD)", date, optional=True)
    data["regional_years"] = ask("Years lived in a designated regional area", float, optional=True)

    labels = list(dict.fromkeys(l for r in rules for e in r.exceptions for l in e["applies_if_any"]))
    print("\nDoes any of these apply to you?")
    data["exceptions_claimed"] = [l for l in labels if ask(f"  {l}? (yes/no, Enter = no)", bool, default=False)]
    return Profile(**data)


def show(answers) -> None:
    for answer in answers:
        print(f"\n{answer.visa} - {answer.stream}: {'ELIGIBLE' if answer.eligible else 'NOT ELIGIBLE'}")
        for r in answer.results:
            print(f"  {'PASS' if r.passed else 'FAIL'}  {r.rule_id}: {r.reason}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a profile against the 485 rules.")
    parser.add_argument("--profile", type=Path, help="JSON file with the answers")
    args = parser.parse_args()

    rules = load_rules()
    profile = (Profile.model_validate_json(args.profile.read_text(encoding="utf-8"))
               if args.profile else ask_profile(rules))
    show(assess(profile, rules))
    print("\nThis checks only the rules we have gathered. It is not a full visa assessment.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
