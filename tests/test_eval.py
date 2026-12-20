import json
from pathlib import Path

from eval.run import grade, has_all
from llm.search import load_index

QUESTIONS = json.loads((Path(__file__).resolve().parent.parent / "eval" / "questions.json").read_text(encoding="utf-8"))


def test_every_expected_fact_is_really_in_the_official_text():
    everything = " ".join(p["text"] for p in load_index())
    for q in QUESTIONS:
        if not q.get("expect_not_found"):
            assert has_all(q.get("find") or q["must"], everything), q["id"]


def test_grading():
    item = {"must": [r"29710"]}
    assert grade(item, "ai", "You need AUD 29,710.") == "correct"
    assert grade(item, "ai", "You need AUD 20,000.") == "wrong"
    assert grade(item, "search", "links") == "no answer"
    assert grade({"expect_not_found": True}, "none", "") == "correct"
    assert grade({"expect_not_found": True}, "ai", "Yes you can.") == "wrong"
