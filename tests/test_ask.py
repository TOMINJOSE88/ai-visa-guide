from datetime import date

from fastapi.testclient import TestClient

from api.main import app, llm_dependency
from llm.adapter import FakeLLM
from llm.ask import ask, find, numbers, small_talk
from llm.processing import processing_answer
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


def test_a_missing_fee_points_to_the_pricing_tool():
    answer = ask("How much does the 189 visa cost?", FakeLLM("NOT_FOUND"))
    assert answer.written_by == "none" and [s.title for s in answer.sources] == ["Visa Pricing Estimator"]
    assert ask("How long can I stay?", FakeLLM("NOT_FOUND")).sources == []


def test_processing_times_come_from_the_dated_table_without_the_model():
    text, _ = processing_answer("how long does a 189 take?", "189", today=date(2026, 12, 25))
    assert "as at 20 December 2026" in text and "90% within 10 months" in text and "485" not in text
    assert len(processing_answer("which visa has fastest approval?", None, today=date(2026, 12, 25))[0].splitlines()) == 10


def test_old_times_are_not_repeated_and_other_questions_are_left_alone():
    assert processing_answer("processing time?", None, today=date(2027, 3, 1)) is None
    for question in ("How long can I stay on the 485?", "Which approved insurer do I need?",
                     "How long does the 189 travel component last?"):
        assert processing_answer(question, None, today=date(2026, 12, 25)) is None, question


def test_greetings_and_thanks_get_a_friendly_reply():
    for message in ("hey how are you?", "Hi!", "G'day mate", "thank you so much"):
        answer = ask(message, FakeLLM("NOT_FOUND"))
        assert answer.written_by == "saved" and "485, 500 or 189" in answer.text, message


def test_a_question_that_starts_with_hello_is_still_answered_as_a_question():
    assert small_talk("hi, can I bring my partner on a student visa?") is None
    assert small_talk("thanks, what documents do I need?") is None


def test_other_ways_of_asking_how_long_a_visa_takes():
    for question in ("485 grant time?", "what is the approval time for a 500", "how long to get my 485 granted?",
                     "when will my 189 be approved?", "485 turnaround", "how long does it take to get a 189"):
        assert processing_answer(question, None, today=date(2026, 12, 25)), question


def test_questions_that_only_sound_like_processing_time():
    for question in ("how long is the 485 granted for?", "will I get approved with IELTS 6?",
                     "what is the application processing fee?", "how long does a skills assessment take?",
                     "do I need approval from my sponsor?"):
        assert processing_answer(question, None, today=date(2026, 12, 25)) is None, question
