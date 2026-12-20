"""Check the gold rules against the newest silver data, and approve them.

    python pipeline/gold.py                        # report only, changes nothing
    python pipeline/gold.py --approve 485-phe-age  # approve one rule you have checked
    python pipeline/gold.py 500                    # the same for the student visa
    python pipeline/gold.py 500 --approve all      # after you have checked every rule
    python pipeline/gold.py 189                    # skilled independent

Rules for all three 485 streams are in gold/485_rules.json; each rule's "stream"
says which silver page it is checked against.

Statuses
    unchanged   the page still gives the same values
    CHANGED     the page gives different values, or its wording changed
    NOT FOUND   the script could not read the value, so check the page yourself
    manual      the value is not in the web pages (check the regulations)

Only --approve writes to the rules file. The script never approves a rule itself.
"""

import argparse
import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from pipeline import skilled_extractors, student_extractors  # noqa: E402

SKILLS = ["overall", "listening", "reading", "writing", "speaking"]
HONG_KONG = ["holds a Hong Kong passport", "holds a British National (Overseas) passport"]
COUNTRIES = {
    "The United Kingdom": "United Kingdom",
    "The United States of America": "United States",
    "Canada": "Canadian",
    "New Zealand": "New Zealand",
    "The Republic of Ireland": "Republic of Ireland",
}


def section(sections: list, phrase: str) -> dict:
    """The one section whose heading contains the phrase."""
    found = [s for s in sections if phrase in s["heading"][-1]]
    if len(found) != 1:
        raise ValueError(f"expected 1 section called '{phrase}', found {len(found)}")
    return found[0]


def number(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"sentence not found: {pattern}")
    return int(match.group(1))


# Each extractor returns (values the page gives, page text they came from).

def extract_age(sections):
    text = section(sections, "Be this age")["text"]
    keywords = {
        "Hong Kong": HONG_KONG[0],
        "British National Overseas": HONG_KONG[1],
        "Masters (research)": "completed a masters degree (research)",
        "Doctoral": "completed a doctoral degree",
    }
    return {
        "operator": "<=",
        "value": number(r"must be (\d+) years of age or under", text),
        "exceptions": [{
            "operator": "<",
            "value": number(r"under (\d+) years of age when", text),
            "applies_if_any": [label for word, label in keywords.items() if word in text],
        }],
    }, text


def extract_timing(sections):
    text = section(sections, "Meet the Temporary Graduate visa study requirement")["text"]
    months = number(r"in the (\d+) months immediately before the day you apply", text)
    return {"operator": "<=", "value": months, "exceptions": []}, text


def test_scores(table: list) -> tuple[dict, list]:
    """Read a score table. Returns ({test: {skill: score}}, [tests not accepted])."""
    rows = {row[0].lower(): row for row in table[1:]}
    if sorted(rows) != sorted(SKILLS):
        raise ValueError("English score table rows are not the expected ones")
    scores, not_accepted = {}, []
    for column, name in enumerate(table[0]):
        if column == 0:
            continue
        name = name.rstrip("*").strip()
        if rows["overall"][column] == "Not accepted":
            not_accepted.append(name)
            continue
        scores[name] = {skill: float(rows[skill][column]) for skill in SKILLS}
    if "IELTS Academic" not in scores:
        raise ValueError("IELTS Academic column not found")
    return scores, not_accepted


def extract_english(sections):
    part = section(sections, "level of English language")
    lines = part["text"].split("\n")

    # The new tables: first for everyone, second for Hong Kong / BNO holders.
    titles = [l for l in lines if l.startswith("Acceptable minimum scores") and "on or after" in l]
    tables = [t for t in part["tables"] if t and "IELTS Academic" in t[0]]
    if len(titles) != 2 or len(tables) != 2 or "Holders" in titles[0] or "Holders" not in titles[1]:
        raise ValueError("English score tables are not laid out as expected")
    since = re.search(r"on or after (\d+ \w+ \d{4})", titles[0])
    if not since:
        raise ValueError("test date not found in the table title")

    start = next((i for i, l in enumerate(lines) if "following countries" in l), None)
    end = next((i for i, l in enumerate(lines) if l.startswith("In the ")), None)
    if start is None or end is None:
        raise ValueError("exempt passport list not found")
    countries = [l.rstrip(".") for l in lines[start + 1:end]]
    unknown = [c for c in countries if c not in COUNTRIES]
    if unknown or not countries:
        raise ValueError(f"unexpected text in the passport list: {unknown}")

    standard, not_accepted = test_scores(tables[0])
    hong_kong, hong_kong_not_accepted = test_scores(tables[1])
    if hong_kong_not_accepted != not_accepted:
        raise ValueError("the two tables do not reject the same tests")

    return {
        "operator": ">=",
        "value": standard,
        "conditions": {
            "not_accepted_tests": not_accepted,
            "test_taken_on_or_after": datetime.strptime(since.group(1), "%d %B %Y").date().isoformat(),
            "test_taken_within_months_before_applying": number(
                r"In the (\d+) months immediately before", part["text"]),
        },
        "exceptions": [
            {"exempt": True,
             "applies_if_any": [f"citizen with a valid {COUNTRIES[c]} passport" for c in countries]},
            {"operator": ">=", "value": hong_kong, "applies_if_any": HONG_KONG},
        ],
    }, part["text"]


def extract_skills_validity(sections):
    text = section(sections, "Have skills and qualifications that Australia needs")["text"]
    years = number(r"valid for a maximum of (\d+) years", text)
    return {"operator": "<=", "value": years, "exceptions": []}, text


def extract_regional_years(sections):
    text = section(sections, "Lived in a designated regional area")["text"]
    years = number(r"at least (\d+) years immediately before applying", text)
    return {"operator": ">=", "value": years, "exceptions": []}, text


def yes_rule(heading: str, sentence: str):
    """A yes/no requirement: the page must still say the sentence."""

    def extract(sections):
        text = section(sections, heading)["text"]
        if sentence not in text:
            raise ValueError(f"sentence not found: {sentence}")
        return {"operator": "==", "value": 1, "exceptions": []}, text

    return extract


EXTRACTORS = {
    "485-phe-australian-study": yes_rule("Have studied with an Australian education provider", "registered on CRICOS"),
    "485-pvew-australian-study": yes_rule("Meet the Temporary Graduate visa study requirement",
                                          "meet the Temporary Graduate visa study requirement"),
    "485-sphe-first-485": yes_rule("Have this visa", "were granted your first Temporary Graduate visa"),
    "485-sphe-regional-study": yes_rule("Australian education provider in a designated regional area",
                                        "must have been based in a designated regional area"),
    "485-phe-age": extract_age,
    "485-phe-completion-timing": extract_timing,
    "485-phe-english": extract_english,
    "485-pvew-age": extract_age,
    "485-pvew-completion-timing": extract_timing,
    "485-pvew-english": extract_english,
    "485-pvew-skills-assessment-age": extract_skills_validity,
    "485-sphe-age": extract_age,
    "485-sphe-regional-years": extract_regional_years,
    **student_extractors.EXTRACTORS,
    **skilled_extractors.EXTRACTORS,
}


def load_sections(silver: Path, stream: str) -> list | None:
    """Sections of the newest silver file for one stream, or None."""
    page = "overview" if stream == "student" else stream
    files = sorted(silver.glob(f"*/{page}/sections.json"))
    if not files:
        return None
    found = json.loads(files[-1].read_text(encoding="utf-8"))["sections"]
    if stream == "points-tested":  # the 189 points table is a page of its own
        found += load_sections(silver, "points-table") or []
    return found


def check(rule: dict, sections: list | None) -> tuple[str, list[str], dict, str | None]:
    """Return (status, detail lines, new values, hash of the source text)."""
    extractor = EXTRACTORS.get(rule["rule_id"])
    if not extractor:
        return "manual", [], {}, None
    if sections is None:
        return "NOT FOUND", [f"no silver data for {rule['stream']}"], {}, None
    try:
        new, text = extractor(sections)
    except (ValueError, IndexError) as exc:
        return "NOT FOUND", [str(exc)], {}, None

    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    details = [f"{key}: gold has {rule.get(key)}\n{' ' * len(key)}  page has {value}"
               for key, value in new.items() if rule.get(key) != value]
    # Catches new conditions that the extractor does not understand.
    if rule.get("source_text_sha256") not in (None, text_hash):
        details.append("the page wording changed since you approved this rule: read it again")
    return ("CHANGED" if details else "unchanged"), details, new, text_hash


def main() -> int:
    parser = argparse.ArgumentParser(description="Check and approve the gold rules.")
    parser.add_argument("visa", nargs="?", default="485", choices=["485", "500", "189"])
    parser.add_argument("--approve", metavar="RULE_ID", help="approve one rule you have checked, or 'all'")
    parser.add_argument("--rules", type=Path, help="default: gold/<visa>_rules.json")
    parser.add_argument("--silver", type=Path, help="default: silver/homeaffairs/<visa>")
    args = parser.parse_args()
    args.rules = args.rules or PROJECT_ROOT / "gold" / f"{args.visa}_rules.json"
    args.silver = args.silver or PROJECT_ROOT / "silver" / "homeaffairs" / args.visa

    if not any(args.silver.glob("*/*/sections.json")):
        print(f"No silver data. Run pipeline/parse.py {args.visa} first.", file=sys.stderr)
        return 1
    rules = json.loads(args.rules.read_text(encoding="utf-8"))

    if args.approve:
        chosen = [r for r in rules if args.approve in (r["rule_id"], "all")]
        if not chosen:
            print(f"No rule called {args.approve}", file=sys.stderr)
            return 1
        failed = False
        for rule in chosen:
            status, details, new, text_hash = check(rule, load_sections(args.silver, rule["stream"]))
            if status == "NOT FOUND":
                print(f"Not approved {rule['rule_id']}, the page could not be read: {details[0]}", file=sys.stderr)
                failed = True
                continue
            for line in details:
                print(line)
            rule.update(new)
            if text_hash:
                rule["source_text_sha256"] = text_hash
            rule["verified_on"] = date.today().isoformat()
            print(f"approved {rule['rule_id']}")
        args.rules.write_text(json.dumps(rules, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 1 if failed else 0

    needs_review = False
    for rule in rules:
        status, details, _, _ = check(rule, load_sections(args.silver, rule["stream"]))
        approved = rule["verified_on"] or "NOT APPROVED"
        print(f"{status:10} {rule['rule_id']:34} {approved}")
        for line in details:
            print(f"    {line}")
        needs_review = needs_review or status in ("CHANGED", "NOT FOUND")
    return 1 if needs_review else 0


if __name__ == "__main__":
    sys.exit(main())
