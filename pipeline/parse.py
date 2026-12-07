"""Turn the newest 485 results file into the silver layer from the project plan.

Input : bronze/homeaffairs/485/<date>/results.json (written by fetch.py),
        or visa485_results.json if there is no bronze results file yet
Output: silver/homeaffairs/485/<date>/<page>/sections.json

Silver holds one row per page section, with any tables split into rows and cells.
A page whose sections have not changed is skipped.

This script reads local files only. Run it from the project folder:

    python pipeline/parse.py
"""

import argparse
import hashlib
import json
import sys
from html.parser import HTMLParser
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE = Path("homeaffairs") / "485"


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


def latest_hash(layer: Path, slug: str) -> str | None:
    """content_sha256 from the newest silver version of this page, or None."""
    files = sorted(layer.glob(f"*/{slug}/sections.json"))
    if not files:
        return None
    return json.loads(files[-1].read_text(encoding="utf-8"))["content_sha256"]


def write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def process_page(page: dict, root: Path) -> tuple[str, str, int]:
    """Write one page to bronze and silver. Returns (slug, status, section count)."""
    last_part = page["url"].rstrip("/").rsplit("/", 1)[-1]
    slug = "overview" if last_part == "temporary-graduate-485" else last_part

    sections = sections_of(page["eligibility"])
    if not sections:
        raise ValueError(f"{slug}: no sections found, refusing to write empty data")

    content_hash = sha256_of(json.dumps(sections, sort_keys=True).encode("utf-8"))
    silver = root / "silver" / SOURCE
    if content_hash == latest_hash(silver, slug):
        return slug, "unchanged", len(sections)

    fetched_at = page["retrieved_at_utc"]
    version = fetched_at[:10]  # YYYY-MM-DD
    if (silver / version / slug).exists():  # changed twice in one day
        version = fetched_at[:19].replace(":", "")

    write_json(
        silver / version / slug / "sections.json",
        {
            "visa": "485",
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


def newest_results(root: Path) -> Path:
    """The latest bronze results.json, else the older file in the project root."""
    found = sorted((root / "bronze" / SOURCE).glob("*/results.json"))
    return found[-1] if found else root / "visa485_results.json"


def main() -> int:
    args_parser = argparse.ArgumentParser(description="Build silver from a results file.")
    args_parser.add_argument("--input", type=Path, help="results file (default: newest in bronze)")
    args_parser.add_argument("--root", type=Path, default=PROJECT_ROOT, help="folder holding bronze/ and silver/")
    args = args_parser.parse_args()
    args.input = args.input or newest_results(args.root)
    print(f"reading {args.input}")

    try:
        result = json.loads(args.input.read_text(encoding="utf-8"))
        if not result.get("complete") or not result.get("pages"):
            raise ValueError("results file is incomplete, so nothing was written")
        for page in result["pages"]:
            slug, status, count = process_page(page, args.root)
            print(f"{status:9} {slug} ({count} sections)")
    except (OSError, KeyError, ValueError) as exc:
        print(f"FAILED: {exc!r}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
