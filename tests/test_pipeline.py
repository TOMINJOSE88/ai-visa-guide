"""The parser and the change detection, on small made-up pages. No network and no saved data needed."""
import json

from pipeline import gold, parse

URL = "https://immi.homeaffairs.gov.au/visas/getting-a-visa/visa-listing/temporary-graduate-485/post-higher-education-work"


def page(age_text: str, fetched="2026-01-01T00:00:00Z") -> dict:
    return {"url": URL, "title": "Post-Higher Education Work", "retrieved_at_utc": fetched,
            "eligibility": {"criteria": [{"title": "Be this age", "description": age_text}]}}


def age_rule(**changes) -> dict:
    rule = {"rule_id": "485-phe-age", "stream": "post-higher-education-work", "operator": "<=", "value": 35,
            "exceptions": [{"operator": "<", "value": 50, "applies_if_any": [gold.HONG_KONG[0]]}]}
    return rule | changes


def age_sections(limit=35) -> list[dict]:
    text = (f"You must be {limit} years of age or under when you apply. "
            "You can be under 50 years of age when you apply if you hold a Hong Kong passport.")
    return [parse.to_row(["Be this age"], [text])]


def test_tables_are_split_into_rows_and_cells():
    html = "<table><tr><th>Skill</th><th>IELTS</th></tr><tr><td><p>overall</p></td><td> 6.5 </td></tr></table>"
    row = parse.to_row(["English"], [{"text": "Scores", "links": ["a", "a"], "html": html}])
    assert row["tables"] == [[["Skill", "IELTS"], ["overall", "6.5"]]]
    assert row["links"] == ["a"] and row["text"] == "Scores"


def test_nested_criteria_keep_their_headings_and_empty_ones_are_dropped():
    rows = parse.sections_of({"criteria": [
        {"title": "English", "criteria": [{"title": "Exemptions", "description": "Some passports."}]}]})
    assert [r["heading"] for r in rows] == [["English", "Exemptions"]]


def test_a_page_is_saved_again_only_when_its_sections_change(tmp_path):
    assert parse.process_page(page("35 or under"), tmp_path)[1] == "saved"
    assert parse.process_page(page("35 or under", "2026-02-01T00:00:00Z"), tmp_path)[1] == "unchanged"
    assert parse.process_page(page("30 or under", "2026-03-01T00:00:00Z"), tmp_path)[1] == "saved"
    saved = sorted(tmp_path.glob("silver/homeaffairs/485/*/*/sections.json"))
    assert len(saved) == 2
    assert json.loads(saved[-1].read_text(encoding="utf-8"))["needs_review"] is True


def test_a_rule_that_matches_the_page_is_unchanged():
    assert gold.check(age_rule(), age_sections())[0] == "unchanged"


def test_a_new_number_on_the_page_is_reported():
    status, details, new, _ = gold.check(age_rule(), age_sections(limit=33))
    assert status == "CHANGED" and new["value"] == 33 and "value" in details[0]


def test_new_wording_is_reported_even_when_the_numbers_match():
    status, details, _, _ = gold.check(age_rule(source_text_sha256="approved-earlier"), age_sections())
    assert status == "CHANGED" and "wording changed" in details[0]


def test_an_unreadable_or_missing_page_is_never_treated_as_unchanged():
    assert gold.check(age_rule(), [parse.to_row(["Be this age"], ["Ask us."])])[0] == "NOT FOUND"
    assert gold.check(age_rule(), None)[0] == "NOT FOUND"
    assert gold.check(age_rule(rule_id="485-something-else"), age_sections())[0] == "manual"


def test_checking_never_approves(tmp_path, monkeypatch, capsys):
    parse.write_json(tmp_path / "silver" / "v1" / "post-higher-education-work" / "sections.json",
                     {"sections": age_sections(limit=33)})
    rules = tmp_path / "rules.json"
    rules.write_text(json.dumps([age_rule(verified_on=None)]), encoding="utf-8")
    before = rules.read_text(encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["gold.py", "--rules", str(rules), "--silver", str(tmp_path / "silver")])
    assert gold.main() == 1
    assert rules.read_text(encoding="utf-8") == before and "CHANGED" in capsys.readouterr().out
