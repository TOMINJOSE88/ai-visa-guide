from fastapi.testclient import TestClient

from api.main import app, llm_dependency
from llm.adapter import FakeLLM
from llm.ask import ask, find, numbers
from llm.search import load_index, search, visa_in

PASSAGES = [
    {"visa": "500", "title": "Money", "text": "You must show AUD29,710 for living costs.", "url": "https://x/500"},
    {"visa": "485", "title": "Be this age", "text": "You must be 35 years of age or under.", "url": "https://x/485"},
]


def reply(text: str, question: str = "How much money do I need?"):
    return ask(question, FakeLLM(text), passages=PASSAGES)


def test_search_finds_the_right_passage_and_respects_the_visa():
    assert search("how much money do I need", passages=PASSAGES)[0]["title"] == "Money"
    assert search("how much money do I need", visa="485", passages=PASSAGES) == []
    assert visa_in("Student visa cost?") == "500" and visa_in("485 or 189?") is None


def test_a_cited_answer_with_the_right_numbers_is_shown():
    answer = reply("You must show AUD 29,710 [S1].")
    assert answer.written_by == "ai" and answer.text == "You must show AUD 29,710."
    assert [s.url for s in answer.sources] == ["https://x/500"]


def test_answers_that_cannot_be_checked_are_replaced_by_links():
    for bad in ("You must show AUD31,000 [S1].", "You need money.", "You need money [S9]."):
        assert reply(bad).written_by == "search", bad


def test_nothing_found_is_said_plainly():
    assert reply("NOT_FOUND").written_by == "none"
    llm = FakeLLM("anything [S1]")
    assert ask("zebra giraffe", llm, passages=PASSAGES).written_by == "none" and llm.calls == []


def test_the_built_index_covers_all_three_visas():
    assert {p["visa"] for p in load_index()} == {"485", "500", "189"}


def test_the_api_answers_and_rejects_empty_questions():
    app.dependency_overrides[llm_dependency] = lambda: FakeLLM("NOT_FOUND")
    try:
        client = TestClient(app)
        assert client.post("/ask", json={"question": "Can I include my partner?"}).json()["written_by"] == "none"
        assert client.post("/ask", json={"question": "  "}).status_code == 422
        assert client.post("/ask", json={"question": "x" * 301}).status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_a_follow_up_uses_the_question_before_it():
    llm = FakeLLM("You must show AUD29,710 [S1].")
    answer = ask("and for that?", llm, passages=PASSAGES, earlier=["How much money for a student visa?"])
    assert answer.written_by == "ai" and "EARLIER QUESTIONS" in llm.calls[0][1]


def test_only_a_few_short_earlier_questions_are_accepted():
    client = TestClient(app)
    for earlier in (["a"] * 4, ["x" * 301]):
        assert client.post("/ask", json={"question": "Can I work?", "earlier": earlier}).status_code == 422


def test_cents_and_visa_numbers_do_not_confuse_the_number_check():
    assert numbers("from AUD2,500.00") == numbers("AUD 2,500") == {"2500"}
    assert numbers("485 500 189") == {"485", "500", "189"}
    assert numbers("IELTS 6.0 or 6.5") == {"6", "6.5"}


def test_a_family_question_always_sees_who_is_allowed():
    for question in ("can i add my partner in 500 visa?", "My wife can come on a student visa, right?"):
        assert find(question, [], None, None)[0]["title"].startswith("About this visa > Include family"), question


def test_a_plain_yes_about_family_is_not_shown():
    assert ask("can i add my partner in 500 visa?", FakeLLM("Yes, you can include your partner [S1].")).written_by == "search"


def test_missing_times_and_fees_point_to_the_official_tool():
    for question, title in (("which visa has fastest approval?", "Visa processing time guide"),
                            ("How long does a 189 take to process?", "Visa processing time guide"),
                            ("How much does the 189 visa cost?", "Visa Pricing Estimator")):
        answer = ask(question, FakeLLM("NOT_FOUND"))
        assert answer.written_by == "none" and [s.title for s in answer.sources] == [title], question
    assert ask("How long can I stay?", FakeLLM("NOT_FOUND")).sources == []
