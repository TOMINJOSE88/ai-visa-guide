"""Turn the newest 485 results file into the silver layer from the project plan.

Input : bronze/homeaffairs/485/<date>/results.json (written by fetch.py),
        or visa485_results.json if there is no bronze results file yet
Output: silver/homeaffairs/485/<date>/<page>/sections.json

Silver holds one row per page section, with any tables split into rows and cells.
A page whose sections have not changed is skipped.

This script reads local files only. Run it from the project folder:

    python pipeline/parse.py          subclass 485
    python pipeline/parse.py 500      subclass 500
    python pipeline/parse.py 189      subclass 189
"""

import argparse
import hashlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from pipeline.fetch import normalize  # noqa: E402

VISAS = {"485": "temporary-graduate-485", "500": "student-500", "189": "skilled-independent-189"}  # visa -> last part of its main page
# For 500 the money and English numbers are in the step-by-step document list, not in the requirements.
DOCUMENT_STEPS = ("Student visa English language requirements", "Evidence you have enough money for your stay")


def source_of(visa: str) -> Path:
    return Path("homeaffairs") / visa


class TableParser(HTMLParser):
    """Collects every <table> as a list of rows, each a list of cell texts."""

    def __init__(self):
        super().__init__()
        self.tables = []
        self.cell = None  # text pieces of the cell being read, or None

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self.cell = []
        elif tag in ("p", "br", "li") and self.cell is not None:
            self.cell.append(" ")

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.tables[-1][-1].append(" ".join("".join(self.cell).split()))
            self.cell = None

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)


def sha256_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def to_row(heading: list[str], values: list) -> dict:
    """Build one section row from plain strings and {text, links, html} blocks."""
    texts, links, tables = [], [], []
    for value in values:
        if isinstance(value, dict):
            texts.append(value.get("text", ""))
            links.extend(value.get("links", []))
            parser = TableParser()
            parser.feed(value.get("html", ""))
            tables.extend(parser.tables)
        elif value:
            texts.append(value)
    return {
        "heading": heading,
        "text": "\n".join(t for t in texts if t),
        "links": list(dict.fromkeys(links)),
        "tables": tables,
    }


def sections_of(eligibility: dict) -> list[dict]:
    """The overview page is one block; stream pages are nested lists of criteria."""
    if "criteria" not in eligibility:
        return [to_row(["Eligibility overview"], [eligibility])]

    rows = []

    def walk(criteria: list, parents: list[str]):
        for item in criteria:
            heading = parents + [item.get("title", "").strip()]
            row = to_row(heading, [item.get("subTitle"), item.get("description")])
            if row["text"] or row["tables"]:
                rows.append(row)
            walk(item.get("criteria") or [], heading)

    walk(eligibility["criteria"], [])
    return rows


def content_sections(schema: dict, url: str) -> list[dict]:
    """A plain content page, such as the points table: one row per heading."""
    return [to_row(["Points table", (item.get("text") or "").strip()], [normalize(item.get("block"), url)])
            for item in schema.get("content", []) if item.get("block")]


def document_sections(schema: dict, url: str) -> list[dict]:
    """The document steps that carry rule values, as ordinary section rows."""
    step = find_step(schema, "Gather your documents")
    if not step:
        raise ValueError("'Gather your documents' was not found")
    return [to_row(["Documents", child["title"].strip()],
                   [normalize(child.get("subTitle"), url), normalize(child.get("description"), url)])
            for child in step["steps"] if child["title"].strip() in DOCUMENT_STEPS]


def find_step(value, title: str):
    if isinstance(value, dict):
        if value.get("title") == title:
            return value
        value = list(value.values())
    if isinstance(value, list):
        for item in value:
            found = find_step(item, title)
            if found:
                return found
    return None


def latest_hash(layer: Path, slug: str) -> str | None:
    """content_sha256 from the newest silver version of this page, or None."""
    files = sorted(layer.glob(f"*/{slug}/sections.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))["content_sha256"]


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def process_page(page: dict, root: Path, visa: str = "485") -> tuple[str, str, int]:
    """Write one page to bronze and silver. Returns (slug, status, section count)."""
    last_part = page["url"].rstrip("/").rsplit("/", 1)[-1]
    slug = "overview" if last_part == VISAS[visa] else last_part

    if slug == "points-table":
        sections = content_sections(page["source_schema"], page["url"])
    else:
        sections = sections_of(page["eligibility"])
    if visa == "500":
        sections += document_sections(page["source_schema"], page["url"])
    if not sections:
        raise ValueError(f"{slug}: no sections found, refusing to write empty data")

    content_hash = sha256_of(json.dumps(sections, sort_keys=True).encode("utf-8"))
    silver = root / "silver" / source_of(visa)
    if content_hash == latest_hash(silver, slug):
        return slug, "unchanged", len(sections)

    fetched_at = page["retrieved_at_utc"]
    version = fetched_at[:10]  # YYYY-MM-DD
    if (silver / version / slug).exists():  # changed twice in one day
        version = fetched_at[:19].replace(":", "")

    write_json(
        silver / version / slug / "sections.json",
        {
            "visa": visa,
            "page": slug,
            "title": (page["title"] or "").strip(),
            "source_url": page["url"],
            "fetched_at": fetched_at,
            "content_sha256": content_hash,
            "needs_review": True,  # you confirm changes before they reach gold
            "sections": sections,
        },
    )
    return slug, "saved", len(sections)


def newest_results(root: Path, visa: str = "485") -> Path:
    """The latest bronze results.json, else the older file in the project root."""
    found = sorted((root / "bronze" / source_of(visa)).glob("*/results.json"))
    return found[-1] if found else root / "visa485_results.json"


def main() -> int:
    args_parser = argparse.ArgumentParser(description="Build silver from a results file.")
    args_parser.add_argument("visa", nargs="?", default="485", choices=VISAS)
    args_parser.add_argument("--input", type=Path, help="results file (default: newest in bronze)")
    args_parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="folder holding bronze/ and silver/")
    args = args_parser.parse_args()
    args.input = args.input or newest_results(args.root, args.visa)
    print(f"reading {args.input}")

    try:
        result = json.loads(args.input.read_text(encoding="utf-8"))
        if not result.get("complete") or not result.get("pages"):
            raise ValueError("results file is incomplete, so nothing was written")
        for page in result["pages"]:
            slug, status, count = process_page(page, args.root, args.visa)
            print(f"{status:9} {slug} ({count} sections)")
    except (OSError, KeyError, ValueError) as exc:
        print(f"FAILED: {exc!r}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
