"""Load the document checklists from gold. Like the rules, only approved ones are used."""
import json
from pathlib import Path

from pydantic import BaseModel

GOLD = Path(__file__).resolve().parent.parent / "gold"
DOCUMENTS_FILE = GOLD / "485_documents.json"
STUDENT_DOCUMENTS_FILE = GOLD / "500_documents.json"
SKILLED_DOCUMENTS_FILE = GOLD / "189_documents.json"


class Block(BaseModel):
    kind: str  # "text" or "item"
    text: str


class Link(BaseModel):
    label: str
    url: str


class DocumentGroup(BaseModel):
    title: str
    family: bool
    blocks: list[Block]
    links: list[Link]


class Checklist(BaseModel):
    stream: str
    source_url: str
    copied_on: str
    verified_on: str | None
    groups: list[DocumentGroup]


def load_checklists(path: Path | None = None, only_approved: bool = True) -> list[Checklist]:
    """All checklists for every visa, or those in one file."""
    found = [Checklist(**item)
             for file in ([path] if path else [DOCUMENTS_FILE, STUDENT_DOCUMENTS_FILE, SKILLED_DOCUMENTS_FILE]) if file.exists()
             for item in json.loads(file.read_text(encoding="utf-8"))]
    return [c for c in found if c.verified_on] if only_approved else found
