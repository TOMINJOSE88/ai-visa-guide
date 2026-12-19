import re
from pathlib import Path

from visa_engine.rules import load_rules

APP_JS = (Path(__file__).resolve().parent.parent / "web" / "app.js").read_text(encoding="utf-8")


def test_chat_offers_every_exception_in_the_rules_with_the_same_wording():
    """A rule exception the chat cannot claim would silently never apply."""
    in_rules = {label for r in load_rules() for e in r.exceptions for label in e["applies_if_any"]}
    in_chat = set(re.findall(r'(?:claim|value): "((?:citizen|holds|completed) [^"]+)"', APP_JS))
    assert in_chat == in_rules
