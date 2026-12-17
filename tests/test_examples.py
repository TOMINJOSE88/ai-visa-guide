from datetime import date

import pytest
from fastapi.testclient import TestClient

from api.main import app
from visa_engine.assess import assess
from visa_engine.examples import examples
from visa_engine.rules import load_rules

PHE = "post-higher-education-work"
PVEW = "post-vocational-education-work"
SPHE = "second-post-higher-education-work"

# What each example should show: stream -> eligible
EXPECTED = {
    "recent-graduate": {PHE: True, PVEW: True, SPHE: True},
    "research-doctorate": {PHE: True, PVEW: False, SPHE: True},
    "course-too-old": {PHE: False, PVEW: False, SPHE: True},
    "uk-passport": {PHE: True, PVEW: True, SPHE: True},
    "hong-kong": {PHE: True, PVEW: True, SPHE: True},
}

# Several "today" values, including month-ends and a leap day, so the dates stay valid.
TODAYS = [date(2026, 12, 17), date(2028, 2, 29), date(2027, 8, 31), date(2026, 3, 31), date(2030, 1, 1)]


@pytest.mark.parametrize("today", TODAYS)
def test_every_example_gives_the_result_it_describes(today):
    rules = load_rules()
    found = {e.id: e for e in examples(today)}
    assert set(found) == set(EXPECTED)
    for example_id, expected in EXPECTED.items():
        got = {a.stream: a.eligible for a in assess(found[example_id].profile, rules)}
        assert got == expected, (example_id, today, got)


def test_examples_have_titles_and_stories():
    for e in examples():
        assert e.title and len(e.story) > 20


def test_examples_endpoint_returns_them_and_is_not_rate_limited():
    client = TestClient(app)
    for _ in range(40):
        assert client.get("/examples").status_code == 200
    body = client.get("/examples").json()
    assert [e["id"] for e in body] == list(EXPECTED)
    assert body[0]["profile"]["application_date"] == date.today().isoformat()
