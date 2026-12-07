import json
from pathlib import Path

from visa_engine.models import Rule

RULES_FILE = Path(__file__).resolve().parent.parent / "gold" / "485_rules.json"


def load_rules(path: Path = RULES_FILE, only_approved: bool = True) -> list[Rule]:
    """Read the gold rules. By default, skip rules a human has not approved."""
    data = json.loads(path.read_text(encoding="utf-8"))
    rules = [Rule(**item) for item in data]
    if only_approved:
        rules = [r for r in rules if r.verified_on is not None]
    return rules
