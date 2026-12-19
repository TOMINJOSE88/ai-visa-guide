import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app, llm_dependency
from llm.adapter import FakeLLM
from visa_engine.student import NOT_CHECKED

client = TestClient(app)
STUDENT = {"age": 24, "passport_country": "India", "application_date": "2026-12-19", "applying_from": "australia",
           "current_visa": "485", "has_coe": True}


def test_student_assessment_has_one_result_with_every_rule():
    answer = client.post("/assess/student", json=STUDENT).json()
    assert answer["visa"] == "500" and answer["eligible"] is False
    assert len(answer["results"]) == len(client.get("/rules?visa=500").json()) == 8
    assert any(r["rule_id"] == "500-location" and not r["passed"] for r in answer["results"])


def test_student_explanation_falls_back_when_the_model_says_nothing_useful():
    app.dependency_overrides[llm_dependency] = lambda: FakeLLM("You are eligible.")
    try:
        explanation = client.post("/explain/student", json=STUDENT).json()
    finally:
        app.dependency_overrides.clear()
    assert explanation["written_by"] == "engine"


def test_the_page_lists_the_same_things_the_department_judges():
    page = (Path(__file__).resolve().parent.parent / "web" / "app.js").read_text(encoding="utf-8")
    listed = re.search(r"const NOT_CHECKED = (\[.*?\]);", page, re.S).group(1)
    assert json.loads(listed) == NOT_CHECKED
