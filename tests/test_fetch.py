import json

from pipeline import fetch
from pipeline.documents import STREAMS, newest_schemas


class FakeResponse:
    status = 200

    def __init__(self, url, schema):
        value = json.dumps(schema).replace('"', "&quot;")
        self.url, self.body = url, f'<input id="x_PageSchemaHiddenField" value="{value}">'.encode()
        self.headers = self

    def get_content_charset(self):
        return "utf-8"

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fake_site(monkeypatch, schema):
    asked = []

    def urlopen(request, timeout):
        asked.append(request.full_url)
        return FakeResponse(request.full_url, schema)

    monkeypatch.setattr(fetch, "urlopen", urlopen)
    monkeypatch.setattr(fetch.time, "sleep", lambda seconds: None)
    return asked


def test_student_visa_asks_for_its_own_page(monkeypatch, tmp_path):
    asked = fake_site(monkeypatch, {"title": "Student visa", "eligibility": {"text": "x"}})
    assert fetch.main(["500", "--bronze", str(tmp_path)]) == 0
    assert asked == [fetch.LISTING + "student-500"]
    assert len(list(tmp_path.glob("*/results.json"))) == 1


def test_checklists_can_read_a_new_485_fetch(monkeypatch, tmp_path):
    block = {"criteria": [{"title": "x"}]}
    fake_site(monkeypatch, {"title": "485", "eligibility": block, "applicant": {"eligibility": block}})
    assert fetch.main(["--bronze", str(tmp_path)]) == 0
    run, schemas = newest_schemas(tmp_path)
    assert set(STREAMS) <= set(schemas)
