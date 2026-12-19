from fastapi.testclient import TestClient

from api.main import app
from pipeline.documents import Blocks, STREAMS, groups_from
from visa_engine.documents import load_checklists


def test_page_html_becomes_text_and_items_without_tables():
    parser = Blocks("https://example.org/visas/485")
    parser.feed('<p>Provide:</p><ul><li>a <a href="/forms/80">Form 80</a></li></ul>'
                '<table><tr><td>Overall 50</td></tr></table>')
    parser.flush()
    assert parser.blocks == [{"kind": "text", "text": "Provide:"}, {"kind": "item", "text": "a Form 80"}]
    assert parser.links == [{"label": "Form 80", "url": "https://example.org/forms/80"}]


def test_advice_steps_are_left_out_and_family_steps_are_marked():
    step = {"steps": [{"title": "Prepare your documents"}, {"title": "Partner documents", "description": "<p>x</p>"}]}
    groups = groups_from(step, "https://example.org/")
    assert [(g["title"], g["family"]) for g in groups] == [("Partner documents", True)]


def test_every_stream_has_a_checklist_with_text():
    checklists = load_checklists(only_approved=False)
    assert [c.stream for c in checklists] == [*STREAMS, "student", "points-tested"]
    assert all(g.blocks for c in checklists for g in c.groups)


def test_the_api_only_serves_approved_checklists():
    served = TestClient(app).get("/documents").json()
    assert [c["stream"] for c in served] == [c.stream for c in load_checklists()]
