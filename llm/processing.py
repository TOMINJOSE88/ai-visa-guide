"""Answer "how long does it take?" from the saved processing times, without the AI.

The figures change often, so they are always shown with their date, and after a while not at all.
"""
import json
import re
from datetime import date
from pathlib import Path

TIMES_FILE = Path(__file__).resolve().parent.parent / "gold" / "processing_times.json"
OLDEST_DAYS = 45  # after this the figures are too old to repeat
ASKS_ABOUT_TIME = re.compile(
    r"processing|\bapproval\b|\b(be|get|gets|getting) approved\b|fastest|quickest|"
    r"how long .*\b(take|takes|wait|decision)\b|\bwait(ing)? time", re.I)


def processing_answer(question: str, visa: str | None, today: date | None = None, path: Path = TIMES_FILE):
    """(text, url) for a question about processing time, or None when we should not answer it."""
    if not ASKS_ABOUT_TIME.search(question) or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    as_at = date.fromisoformat(data["as_at"])
    if ((today or date.today()) - as_at).days > OLDEST_DAYS:
        return None
    rows = [t for t in data["times"] if not visa or t["visa"] == visa]
    lines = [f"Processing time guide, as at {as_at.day} {as_at:%B %Y}:"]
    lines += [f"• {t['visa']} {t['stream']}: half within {t['half']}, 90% within {t['most']}" for t in rows]
    lines.append("These are guides, not promises, and they change. Check the official tool for today's figure.")
    return "\n".join(lines), data["url"]
