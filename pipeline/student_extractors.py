"""Read the subclass 500 (student) values out of the silver sections. Used by gold.py."""
import re
from datetime import datetime

PAGE = "Documents"


def section(sections: list, start: str) -> dict:
    """The one section whose own heading starts with these words."""
    found = [s for s in sections if s["heading"][-1].startswith(start)]
    if len(found) != 1:
        raise ValueError(f"expected 1 section starting '{start}', found {len(found)}")
    return found[0]


def number(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    if not match:
        raise ValueError(f"sentence not found: {pattern}")
    return int(match.group(1).replace(",", ""))


def lines_between(text: str, after: str, before: str) -> list[str]:
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if after in l), None)
    if start is None:
        raise ValueError(f"line not found: {after}")
    end = next((i for i in range(start + 1, len(lines)) if before in lines[i]), len(lines))
    found = [l.rstrip(" .;").removesuffix(", or").removesuffix(", and") for l in lines[start + 1:end]]
    if not found:
        raise ValueError(f"nothing listed after: {after}")
    return found


def exempt(labels: list[str]) -> list[dict]:
    return [{"exempt": True, "applies_if_any": labels}]


def extract_enrolment(sections):
    text = section(sections, "Be enrolled in a course")["text"]
    if "You must provide a Confirmation of Enrolment (CoE)" not in text:
        raise ValueError("the enrolment sentence has changed")
    others = lines_between(text, "You do not need to provide a Confirmation of Enrolment", "@@end")
    return {"operator": "==", "value": 1, "exceptions": exempt(others)}, text


def extract_health_cover(sections):
    text = section(sections, "Have adequate health insurance")["text"]
    if "must be covered by Overseas Student Health Cover" not in text:
        raise ValueError("the health cover sentence has changed")
    others = lines_between(text, "You do not need to have OSHC if you are", "How to get")
    return {"operator": "==", "value": 1, "exceptions": exempt(others)}, text


OLD_NAMES = {"(IELTS)": ["IELTS Academic", "IELTS General Training"], "(TOEFL iBT)": ["TOEFL iBT"],
             "(CAE)": ["C1 Advanced"], "(PTE)": ["PTE Academic"], "(OET)": ["OET"]}
TIERS = ["none", "elicos_10_weeks", "elicos_20_weeks"]


def tiers(cells: list[str]) -> dict:
    """One row of a score table. Excluded or letter-grade cells are left out."""
    return {tier: float(cell) for tier, cell in zip(TIERS, cells) if re.fullmatch(r"\d+(\.\d+)?", cell)}


def score_tables(tables: list) -> tuple[dict, dict]:
    old = next((t for t in tables if any("(IELTS)" in row[0] for row in t)), None)
    new = next((t for t in tables if any(row[0] == "IELTS Academic" for row in t)), None)
    if not old or not new:
        raise ValueError("English score tables not found")
    current = {row[0].rstrip("*"): tiers(row[1:]) for row in new[1:]}
    earlier = {}
    for row in old[1:]:
        names = next((v for k, v in OLD_NAMES.items() if k in row[0]), None)
        if names is None:
            raise ValueError(f"unknown test in the older table: {row[0]}")
        for name in names:
            earlier[name] = tiers(row[1:])
    return current, earlier


def extract_english(sections):
    scores = section(sections, "Student visa English language requirements")
    exemptions = section(sections, "English language evidence exemptions")["text"]
    tests = section(sections, "English language tests")["text"]
    current, earlier = score_tables(scores["tables"])
    since = re.search(r"Test taken on or after (\d+ \w+ \d{4})", scores["text"])
    if not since:
        raise ValueError("test date not found above the score table")
    labels = lines_between(exemptions, "if one of the following applies", "Note:")
    return {
        "operator": ">=",
        "value": {"current": current, "earlier": earlier},
        "exceptions": exempt(labels),
        "conditions": {
            "current_from": datetime.strptime(since.group(1), "%d %B %Y").date().isoformat(),
            "test_taken_within_months_before_applying": 12 * number(r"within the (\d+) years before you lodged", tests),
            "online_tests_not_accepted": [l for l in lines_between(tests, "Examples of online tests", "From ")
                                          if l != "TOEFL iBT"],
        },
    }, "\n".join([tests, exemptions, scores["text"], str(scores["tables"])])


def extract_money(sections):
    text = section(sections, "Evidence you have enough money")["text"]
    money = r"AUD([\d,]+)"
    value = {
        "living_student": number(r"students - " + money, text),
        "living_partner": number(r"partners coming with you - " + money, text),
        "living_child": number(r"a child coming with you - " + money, text),
        "school_child": number(r"schooling costs of at least " + money, text),
        "travel_east_or_southern_africa": number(money + r" for travel costs if you are applying from East or Southern Africa", text),
        "travel_west_africa": number(money + r" for travel costs if you are applying from West Africa", text),
        "travel_elsewhere": number(money + r" for travel costs if you are applying from anywhere else", text),
        "travel_in_australia": number(money + r" for travel costs if you are applying in Australia", text),
        "travel_returning_to_africa": number(r"returning to Africa include " + money, text),
        "income_alone": number(r"annual income of at least " + money, text),
        "income_with_family": number(r"income must be at least " + money, text),
    }
    others = ["secondary exchange student with an AASES form", "Department of Foreign Affairs and Trade letter of support",
              "Department of Defence letter of support"]
    for word in ("Secondary exchange students", "(DFAT) students", "Department of Defence students"):
        if word not in text:
            raise ValueError(f"other ways to show funds have changed: {word}")
    return {"operator": ">=", "value": value, "exceptions": exempt(others)}, text


def extract_location(sections):
    text = section(sections, "Apply from the right location")["text"]
    blocked = re.findall(r"^Subclass (\d{3})", text, re.MULTILINE)
    since = re.search(r"From (\d+ \w+ \d{4})", text)
    if not blocked or not since or "must be lodged outside Australia" not in text:
        raise ValueError("the rules about where to apply have changed")
    ways = [s["heading"][-1] for s in sections
            if len(s["heading"]) == 2 and s["heading"][0].startswith("Meet an exemption to apply for a further")]
    if not ways:
        raise ValueError("the exemptions for applying in Australia were not found")
    since = datetime.strptime(since.group(1), "%d %B %Y").date().isoformat()
    return {"operator": "==", "value": {"blocked_visas": blocked}, "conditions": {"from": since},
            "exceptions": [{"applies_if_any": ways}]}, text + "\n" + "\n".join(ways)


def extract_family(sections):
    main = section(sections, "Meet an exemption if you want to include family")
    ways = [s["heading"][-1] for s in sections
            if len(s["heading"]) == 2 and s["heading"][0] == main["heading"][-1]]
    if not ways:
        raise ValueError("the family exemptions were not found")
    return {"operator": "==", "value": 1, "exceptions": [{"applies_if_any": ways}]}, main["text"] + "\n" + "\n".join(ways)


def extract_school_age(sections):
    text = section(sections, "Be a certain age")["text"]
    value = {"min_age": number(r"aged (\d+) or older", text)}
    for limit, year in re.findall(r"less than (\d+) years old when you begin Year (\d+)", text):
        value[f"year_{year}_under"] = int(limit)
    if len(value) != 5:
        raise ValueError("expected age limits for Years 9 to 12")
    return {"operator": "<", "value": value, "exceptions": []}, text


def extract_welfare(sections):
    text = section(sections, "Make Welfare arrangements")["text"]
    return {"operator": ">=", "value": number(r"under (\d+) years of age", text), "exceptions": []}, text


EXTRACTORS = {
    "500-enrolment": extract_enrolment,
    "500-english": extract_english,
    "500-health-cover": extract_health_cover,
    "500-money": extract_money,
    "500-location": extract_location,
    "500-family": extract_family,
    "500-school-age": extract_school_age,
    "500-welfare": extract_welfare,
}
