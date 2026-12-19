import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from visa_engine.skilled import NOT_CHECKED

client = TestClient(app)
SKILLED = {"age": 28, "invitation_date": "2026-12-19", "in_australia": False, "has_skills_assessment": True,
           "skills_assessment_date": "2026-06-01", "occupation_on_list": True, "english_level": "proficient",
           "overseas_years": 3, "qualification": "bachelor", "partner": "single_or_citizen"}


def test_skilled_assessment_gives_points_line_by_line():
    answer = client.post("/assess/skilled", json=SKILLED).json()
    assert answer["visa"] == "189" and answer["eligible"] is True
    assert sum(answer["points"].values()) == 70 and answer["pass_mark"] == 65
    assert len(answer["results"]) == len(client.get("/rules?visa=189").json()) == 6


def test_the_page_lists_the_same_things_the_department_judges():
    page = (Path(__file__).resolve().parent.parent / "web" / "app.js").read_text(encoding="utf-8")
    listed = re.search(r"const SKILLED_NOT_CHECKED = (\[.*?\]);", page, re.S).group(1)
    assert json.loads(listed) == NOT_CHECKED
