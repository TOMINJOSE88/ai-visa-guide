"""Build the document checklists (gold) from the saved Home Affairs pages.

    python pipeline/documents.py                  rebuild gold/485_documents.json
    python pipeline/documents.py 500              rebuild gold/500_documents.json (student)
    python pipeline/documents.py 189              rebuild gold/189_documents.json (skilled)
    python pipeline/documents.py --approve all    stamp it after you have checked it

The official wording is copied, never rewritten. A checklist is only shown once approved, and a
rebuild clears the approval of any stream whose text has changed.
"""
import argparse
import hashlib
import json
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parent.parent
BRONZE = ROOT / "bronze" / "homeaffairs" / "485"
SILVER = ROOT / "silver" / "homeaffairs" / "485"
GOLD = ROOT / "gold" / "485_documents.json"
STREAMS = ["post-higher-education-work", "post-vocational-education-work", "second-post-higher-education-work"]
NOT_DOCUMENTS = {"Provide accurate information", "Tell us you are getting help", "Prepare your documents"}


class Blocks(HTMLParser):
    """Turn page HTML into paragraphs and list items. Score tables are left out."""

    BREAKS = {"p", "li", "ul", "ol", "div", "h2", "h3", "h4", "h5", "h6"}

    def __init__(self, base_url):
        super().__init__()
        self.base_url = base_url
        self.blocks, self.links = [], []
        self.parts, self.kind, self.tables, self.href, self.label = [], "text", 0, None, []

    def flush(self):
        text = " ".join("".join(self.parts).split())
        if text:
            self.blocks.append({"kind": self.kind, "text": text})
        self.parts, self.kind = [], "text"

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self.flush()
            self.tables += 1
        elif tag in self.BREAKS:
            self.flush()
            if tag == "li":
                self.kind = "item"
        elif tag == "br":
            self.parts.append(" ")
        elif tag == "a":
            href = dict(attrs).get("href", "")
            if href and not href.startswith("#"):
                self.href, self.label = urljoin(self.base_url, href), []

    def handle_endtag(self, tag):
        if tag == "table":
            self.tables -= 1
        elif tag in self.BREAKS:
            self.flush()
        elif tag == "a" and self.href:
            label = " ".join("".join(self.label).split())
            if label and not self.tables:
                self.links.append({"label": label, "url": self.href})
            self.href = None

    def handle_data(self, data):
        if not self.tables:
            self.parts.append(data)
            if self.href:
                self.label.append(data)


def find_step(value, title):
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


def groups_from(step, base_url):
    groups = []
    for child in step["steps"]:
        title = child["title"].strip()
        if title in NOT_DOCUMENTS:
            continue
        parser = Blocks(base_url)
        parser.feed((child.get("subTitle") or "") + (child.get("description") or ""))
        parser.flush()
        groups.append({"title": title, "family": title.startswith(("Partner", "Dependants", "Children")),
                       "blocks": parser.blocks, "links": parser.links})
    return groups


def newest_silver():
    """The newest dated silver run that has every stream."""
    for run in sorted(SILVER.iterdir(), reverse=True):
        if all((run / stream / "sections.json").exists() for stream in STREAMS):
            return run
    raise SystemExit(f"No complete run in {SILVER}. Run pipeline/parse.py first.")


def newest_schemas(folder=BRONZE):
    """Page data for every stream from the newest complete fetch.

    fetch.py keeps it inside results.json. The first run saved one source_schema.json per page.
    """
    for run in sorted(folder.iterdir(), reverse=True):
        results = run / "results.json"
        if results.exists():
            pages = json.loads(results.read_text(encoding="utf-8"))["pages"]
            found = {page["url"].rstrip("/").rsplit("/", 1)[-1]: page["source_schema"] for page in pages}
        else:
            files = {stream: run / stream / "source_schema.json" for stream in STREAMS}
            found = {s: json.loads(f.read_text(encoding="utf-8")) for s, f in files.items() if f.exists()}
        if all(stream in found for stream in STREAMS):
            return run.name, found
    raise SystemExit(f"No complete run in {folder}. Run pipeline/fetch.py first.")


def build(previous):
    (run, schemas), silver = newest_schemas(), newest_silver()
    print(f"reading the fetch from {run}")
    before = {entry["stream"]: entry for entry in previous}
    entries = []
    for stream in STREAMS:
        page = json.loads((silver / stream / "sections.json").read_text(encoding="utf-8"))
        step = find_step(schemas[stream], "Gather your documents")
        if not step:
            raise SystemExit(f"{stream}: 'Gather your documents' was not found. The page may have changed.")
        groups = groups_from(step, page["source_url"])
        digest = hashlib.sha256(json.dumps(groups, sort_keys=True).encode("utf-8")).hexdigest()
        old = before.get(stream, {})
        same = old.get("source_text_sha256") == digest
        # "copied_on" is the day of the fetch the words came from.
        entries.append({"stream": stream, "source_url": page["source_url"],
                        "copied_on": run[:10], "source_text_sha256": digest,
                        "verified_on": old.get("verified_on") if same else None,
                        "groups": groups})
    return entries


# The visas with a single checklist: its stream name, and the address of the page that holds it.
SINGLE = {"500": ("student", "student-500"), "189": ("points-tested", "points-tested")}


def build_single(visa, previous):
    """The one checklist for subclass 500 or 189, from the newest fetch."""
    stream, address = SINGLE[visa]
    runs = sorted((ROOT / "bronze" / "homeaffairs" / visa).glob("*/results.json"))
    if not runs:
        raise SystemExit(f"No fetch yet. Run pipeline/fetch.py {visa} first.")
    pages = json.loads(runs[-1].read_text(encoding="utf-8"))["pages"]
    page = next((p for p in pages if p["url"].rstrip("/").endswith(address)), None)
    step = page and find_step(page["source_schema"], "Gather your documents")
    if not step:
        raise SystemExit(f"{stream}: 'Gather your documents' was not found. The page may have changed.")
    groups = groups_from(step, page["url"])
    digest = hashlib.sha256(json.dumps(groups, sort_keys=True).encode("utf-8")).hexdigest()
    old = next((e for e in previous if e["stream"] == stream), {})
    return [{"stream": stream, "source_url": page["url"], "copied_on": runs[-1].parent.name[:10],
             "source_text_sha256": digest,
             "verified_on": old.get("verified_on") if old.get("source_text_sha256") == digest else None,
             "groups": groups}]


def main():
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("visa", nargs="?", default="485", choices=["485", "500", "189"])
    args.add_argument("--approve", choices=[*STREAMS, "student", "points-tested", "all"], help="mark a checklist as checked by you")
    options = args.parse_args()

    path = GOLD.with_name(f"{options.visa}_documents.json")
    previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    entries = build(previous) if options.visa == "485" else build_single(options.visa, previous)
    for entry in entries:
        if options.approve in (entry["stream"], "all"):
            entry["verified_on"] = date.today().isoformat()
        state = f"approved {entry['verified_on']}" if entry["verified_on"] else "NOT APPROVED"
        print(f"{entry['stream']}: {len(entry['groups'])} groups, {state}")
        for group in entry["groups"]:
            print(f"    - {group['title']}{' (family only)' if group['family'] else ''}")
    path.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
