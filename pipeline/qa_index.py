"""Build the text the question box searches: gold/ask_index.json.

    python pipeline/qa_index.py

It takes the newest silver sections of each visa and the approved document checklists.
The words are Home Affairs' own. Run it again after fetch.py and parse.py.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from visa_engine.documents import load_checklists  # noqa: E402

OUT = ROOT / "gold" / "ask_index.json"
LONGEST = 1800  # characters in one passage


def split(text: str, longest: int = LONGEST) -> list[str]:
    """Cut long text between lines, so a passage never stops half way through a sentence."""
    parts, current = [], ""
    for line in text.splitlines():
        if current and len(current) + len(line) > longest:
            parts.append(current.strip())
            current = ""
        current += line + "\n"
    parts.append(current.strip())
    return [p for p in parts if p]


def section_text(section: dict) -> str:
    rows = [" | ".join(cell for cell in row) for table in section.get("tables", []) for row in table]
    return "\n".join([section.get("text", ""), *rows]).strip()


def silver_passages(visa: str) -> list[tuple]:
    newest = {}
    for file in sorted((ROOT / "silver" / "homeaffairs" / visa).glob("*/*/sections.json")):
        newest[file.parent.name] = file  # sorted by date, so the last one wins
    found = []
    for file in newest.values():
        page = json.loads(file.read_text(encoding="utf-8"))
        for section in page["sections"]:
            title = " > ".join(h for h in section["heading"] if h)
            found.append((visa, title, section_text(section), page["source_url"]))
    return found


def plain(markup: str) -> str:
    """Page HTML as lines of text, with table cells kept apart."""
    markup = re.sub(r"</t[dh]>", " | ", markup or "")
    markup = re.sub(r"</(p|li|tr|h[1-6]|div)>|<br ?/?>", "\n", markup)
    text = html.unescape(re.sub(r"<[^>]+>", "", markup))
    lines = (" ".join(line.split()).strip(" |") for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def about_passages(visa: str) -> list[tuple]:
    """The summary and "About this visa" text: cost, length of stay, what you can do."""
    runs = sorted((ROOT / "bronze" / "homeaffairs" / visa).glob("*/results.json"), key=lambda f: f.parent.name)
    if not runs:
        return []
    found = []
    for page in json.loads(runs[-1].read_text(encoding="utf-8"))["pages"]:
        source = page["source_schema"].get("applicant", page["source_schema"])
        slug = page["url"].rstrip("/").rsplit("/", 1)[-1]
        stream = f" ({slug.replace('-', ' ')})" if visa == "485" else ""
        summary = plain((source.get("overview") or {}).get("notes", ""))
        if summary:
            found.append((visa, f"Overview{stream}", summary, page["url"]))
        for item in (source.get("aboutVisa") or {}).get("content", []):
            found.append((visa, f"About this visa > {item.get('text', '').strip()}{stream}",
                          plain(item.get("block")), page["url"]))
    return found


def checklist_passages() -> list[tuple]:
    found = []
    for checklist in load_checklists():
        visa = {"student": "500", "points-tested": "189"}.get(checklist.stream, "485")
        for group in checklist.groups:
            text = "\n".join(block.text for block in group.blocks)
            found.append((visa, f"Documents > {group.title}", text, checklist.source_url))
    return found


def build() -> list[dict]:
    passages, seen = [], set()
    found = [p for visa in ("485", "500", "189") for p in [*about_passages(visa), *silver_passages(visa)]] + checklist_passages()
    for visa, title, text, url in found:
        for part in split(text):
            key = (visa, " ".join(part.split()).lower())
            # The three 485 streams repeat a lot of text: keep it once. Very short scraps answer nothing.
            if key in seen or len(part) < 40:
                continue
            seen.add(key)
            passages.append({"visa": visa, "title": title, "text": part, "url": url})
    return passages


if __name__ == "__main__":
    index = build()
    if {p["visa"] for p in index} != {"485", "500", "189"}:
        raise SystemExit("A visa has no text. Run fetch.py and parse.py for it first.")
    OUT.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for visa in ("485", "500", "189"):
        print(visa, sum(p["visa"] == visa for p in index), "passages")
