from fastapi.testclient import TestClient
from starlette.requests import Request

from api.limits import Limits, SlidingWindow, client_ip
from api.main import app, llm_dependency
from llm.adapter import FakeLLM
from tests.test_checks import make_profile

client = TestClient(app)
PROFILE = make_profile().model_dump(mode="json")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def request_with(headers: dict, host="9.9.9.9") -> Request:
    return Request({"type": "http", "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
                    "client": (host, 1234)})


# --- the window itself ---

def test_window_blocks_after_the_limit_and_frees_up_later():
    clock = Clock()
    window = SlidingWindow(limit=2, window=60, clock=clock)
    assert window.allow("a") and window.allow("a")
    assert not window.allow("a")
    clock.now = 59
    assert not window.allow("a")
    clock.now = 60
    assert window.allow("a")


def test_window_counts_each_visitor_separately():
    window = SlidingWindow(limit=1, window=60, clock=Clock())
    assert window.allow("a") and window.allow("b")
    assert not window.allow("a")


def test_retry_after_is_a_positive_number_of_seconds():
    clock = Clock()
    window = SlidingWindow(limit=1, window=60, clock=clock)
    window.allow("a")
    clock.now = 20
    assert 40 <= window.retry_after("a") <= 41
    assert window.retry_after("nobody") == 1


def test_zero_limit_blocks_everything():
    assert not SlidingWindow(limit=0, window=60, clock=Clock()).allow("a")


# --- who is calling ---

def test_forwarded_header_is_ignored_by_default():
    request = request_with({"X-Forwarded-For": "1.2.3.4"})
    assert client_ip(request, proxy_hops=0) == "9.9.9.9"


def test_one_trusted_proxy_uses_the_last_entry_so_it_cannot_be_faked():
    # The caller wrote "6.6.6.6". Our proxy appended the real address, 1.2.3.4.
    request = request_with({"X-Forwarded-For": "6.6.6.6, 1.2.3.4"})
    assert client_ip(request, proxy_hops=1) == "1.2.3.4"


def test_missing_header_falls_back_to_the_connection_address():
    assert client_ip(request_with({}), proxy_hops=1) == "9.9.9.9"


# --- the API ---

def test_general_limit_returns_429_with_retry_after():
    app.state.limits = Limits(general=SlidingWindow(2, 60), ai_visitor=SlidingWindow(99, 60), ai_total=SlidingWindow(99, 60))
    assert client.post("/assess", json=PROFILE).status_code == 200
    assert client.post("/assess", json=PROFILE).status_code == 200
    blocked = client.post("/assess", json=PROFILE)
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) >= 1
    assert "wait" in blocked.json()["detail"].lower()


def test_health_rules_and_page_are_not_limited():
    app.state.limits = Limits(general=SlidingWindow(0, 60), ai_visitor=SlidingWindow(0, 60), ai_total=SlidingWindow(0, 60))
    assert client.get("/health").status_code == 200
    assert client.get("/rules").status_code == 200
    assert client.get("/").status_code == 200


def test_ai_limit_falls_back_to_engine_text_instead_of_failing():
    app.state.limits = Limits(general=SlidingWindow(99, 60), ai_visitor=SlidingWindow(1, 600), ai_total=SlidingWindow(99, 60))
    app.dependency_overrides[llm_dependency] = lambda: FakeLLM("You are eligible [485-phe-age].")
    try:
        first = client.post("/explain", json=PROFILE).json()
        second = client.post("/explain", json=PROFILE)
    finally:
        app.dependency_overrides.clear()
    assert any(e["written_by"] == "ai" for e in first)
    assert second.status_code == 200
    assert all(e["written_by"] == "engine" for e in second.json())


def test_total_ai_limit_applies_across_visitors():
    limits = Limits(general=SlidingWindow(99, 60), ai_visitor=SlidingWindow(99, 600), ai_total=SlidingWindow(1, 60))
    assert limits.ai_allowed("a")
    assert not limits.ai_allowed("b")


def test_limits_read_from_environment(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "7")
    monkeypatch.setenv("AI_PER_VISITOR", "not a number")
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    limits = Limits.from_env()
    assert limits.general.limit == 7
    assert limits.ai_visitor.limit == 5  # bad value falls back to the default
    assert limits.proxy_hops == 1
