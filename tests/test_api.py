from fastapi.testclient import TestClient

from api.main import app
from tests.test_checks import make_profile

client = TestClient(app)


def test_health():
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["approved_rules"] == 31


def test_rules_lists_only_approved_rules_with_sources():
    rules = client.get("/rules").json()
    assert len(rules) == 17
    assert all(r["verified_on"] and r["source_url"] for r in rules)


def test_rules_can_be_filtered_by_stream():
    rules = client.get("/rules", params={"stream": "second-post-higher-education-work"}).json()
    assert {"485-sphe-age", "485-sphe-regional-years"} <= {r["rule_id"] for r in rules}
    assert all(r["stream"] == "second-post-higher-education-work" for r in rules)


def test_assess_good_profile():
    response = client.post("/assess", json=make_profile().model_dump(mode="json"))
    assert response.status_code == 200
    answers = {a["stream"]: a for a in response.json()}
    assert len(answers) == 3
    assert all(a["eligible"] for a in answers.values())


def test_assess_reports_why_a_stream_fails():
    response = client.post("/assess", json=make_profile(age=40).model_dump(mode="json"))
    answers = {a["stream"]: a for a in response.json()}
    assert answers["post-higher-education-work"]["eligible"] is False
    failed = [r for r in answers["post-higher-education-work"]["results"] if not r["passed"]]
    assert failed[0]["rule_id"] == "485-phe-age" and "40" in failed[0]["reason"]


def test_assess_rejects_bad_input():
    assert client.post("/assess", json={"age": -5}).status_code == 422
    assert client.post("/assess", json={"age": "abc", "passport_country": "India"}).status_code == 422


def test_home_page_is_served_and_api_routes_still_win():
    page = client.get("/")
    assert page.status_code == 200 and "485" in page.text
    assert client.get("/app.js").status_code == 200
    assert client.get("/health").json()["status"] == "ok"
