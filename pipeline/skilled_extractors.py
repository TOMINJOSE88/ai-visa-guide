"""Read the subclass 189 (skilled independent) values out of the silver sections. Used by gold.py."""
import re

from pipeline.student_extractors import number, section


def band(label: str) -> list:
    """'at least 25 but less than 33 years' -> [25, 33]. A missing end is None."""
    lower = re.search(r"at least (\d+)", label, re.I)
    upper = re.search(r"less than (\d+)", label, re.I)
    if not lower and not upper:
        raise ValueError(f"unexpected row in a points table: {label}")
    return [int(lower.group(1)) if lower else 0, int(upper.group(1)) if upper else None]


def bands(table: list) -> list:
    return [[*band(label), int(points)] for label, points in table[1:]]


def table_of(sections: list, heading: str, index: int = 0) -> list:
    tables = section(sections, heading)["tables"]
    if len(tables) <= index:
        raise ValueError(f"points table missing under '{heading}'")
    return tables[index]


def points_for(table: list, phrase: str) -> int:
    found = [int(points) for label, points in table[1:] if phrase in label]
    if len(found) != 1:
        raise ValueError(f"expected 1 row about '{phrase}', found {len(found)}")
    return found[0]


HEADINGS = ["Age", "English language skills", "Skilled employment experience", "Educational qualifications",
            "Specialist education qualification", "Australian study requirement", "Professional Year in Australia",
            "Credentialled community language", "Study in regional Australia", "Partner skills"]


def extract_points(sections):
    requirement = section(sections, "Be able to score")["text"]
    work = section(sections, "Skilled employment experience")["text"]
    education = table_of(sections, "Educational qualifications")
    partner = table_of(sections, "Partner skills")
    english = table_of(sections, "English language skills")
    one = lambda heading: int(table_of(sections, heading)[1][1])
    value = {
        "pass_mark": number(r"score of (\d+) points", requirement),
        "age": bands(table_of(sections, "Age")),
        "english": {"competent": points_for(english, "Competent"), "proficient": points_for(english, "Proficient"),
                    "superior": points_for(english, "Superior")},
        "overseas_work": bands(table_of(sections, "Skilled employment experience", 0)),
        "australian_work": bands(table_of(sections, "Skilled employment experience", 1)),
        "work_cap": number(r"maximum number of points that can be awarded is (\d+)", work),
        "qualification": {"doctorate": points_for(education, "A Doctorate from"),
                          "bachelor": points_for(education, "Bachelor degree"),
                          "diploma": points_for(education, "diploma or trade"),
                          "recognised": points_for(education, "recognised by the relevant assessing authority")},
        "specialist_education": one("Specialist education qualification"),
        "australian_study": one("Australian study requirement"),
        "professional_year": one("Professional Year in Australia"),
        "community_language": one("Credentialled community language"),
        "regional_study": one("Study in regional Australia"),
        "partner": {"skilled": int(partner[1][1]), "competent_english": int(partner[2][1]),
                    "single_or_citizen": points_for(partner, "You are single"), "neither": 0},
    }
    used = [section(sections, heading) for heading in HEADINGS]
    text = requirement + "\n" + "\n".join(f"{s['text']}\n{s['tables']}" for s in used)
    return {"operator": ">=", "value": value, "exceptions": []}, text


def extract_age(sections):
    text = section(sections, "Be this age")["text"]
    return {"operator": "<", "value": number(r"aged under (\d+) when we invite you", text), "exceptions": []}, text


def extract_visa_held(sections):
    text = section(sections, "Have this visa")["text"]
    bridging = re.findall(r"Bridging visa ([ABC]) - BV", text)
    provisional = re.findall(r"\(subclass (49\d)\)", text)
    if bridging != ["A", "B", "C"] or not provisional:
        raise ValueError("the visas you may hold have changed")
    years = number(r"held that visa for at least (\d+) years", text)
    return {"operator": "==", "value": {"provisional_visas": provisional, "provisional_years": years},
            "exceptions": []}, text


def extract_skills_assessment(sections):
    text = section(sections, "Have a suitable skills assessment")["text"]
    years = number(r"in the (\d+) years before the date of your invitation", text)
    return {"operator": "<=", "value": years, "exceptions": []}, text


def extract_english(sections):
    text = section(sections, "Have this level of English")["text"]
    if "at least competent English" not in text:
        raise ValueError("the English level has changed")
    return {"operator": ">=", "value": 1, "exceptions": []}, text


def extract_occupation(sections):
    text = section(sections, "Meet the skills requirement")["text"]
    if "must be on the relevant list" not in text:
        raise ValueError("the occupation sentence has changed")
    return {"operator": "==", "value": 1, "exceptions": []}, text


EXTRACTORS = {
    "189-age": extract_age,
    "189-visa-held": extract_visa_held,
    "189-skills-assessment": extract_skills_assessment,
    "189-english": extract_english,
    "189-occupation": extract_occupation,
    "189-points": extract_points,
}
