"""Find the passages of the official pages that best match a question (BM25, no extra packages)."""
import json
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

INDEX_FILE = Path(__file__).resolve().parent.parent / "gold" / "ask_index.json"

STOPWORDS = set("""a about am an and any are as at be been but by can could do does for from had has have how i if in into
is it its may me much my need needed of on or our should so than that the their them then there these they this to us
visa visas was we what when where which who why will with would you your australia australian""".split())

# Words people use, and the word the official pages use for the same thing.
SAME = {"add": "include", "join": "include", "spouse": "partner", "wife": "partner", "husband": "partner", "kid": "child", "children": "child",
        "dependant": "child", "dependent": "child", "fee": "cost", "price": "cost", "money": "fund",
        "saving": "fund", "job": "work", "employment": "work", "ielts": "english", "pte": "english",
        "paperwork": "document", "bring": "include", "old": "age", "insurance": "health", "oshc": "health"}


def words(text: str) -> list[str]:
    found = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOPWORDS:
            continue
        for ending in ("ing", "s"):
            if len(word) > len(ending) + 2 and word.endswith(ending) and not word.endswith("ss"):
                word = word[: -len(ending)]
                break
        found.append(SAME.get(word, word))
    return found


def visa_in(question: str) -> str | None:
    """The visa a question names, if it names exactly one."""
    text = question.lower()
    names = {"485": r"\b485\b|graduate visa", "500": r"\b500\b|student visa", "189": r"\b189\b|skilled independent"}
    found = [visa for visa, pattern in names.items() if re.search(pattern, text)]
    return found[0] if len(found) == 1 else None


@lru_cache(maxsize=1)
def load_index(path: Path = INDEX_FILE) -> tuple:
    return tuple(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else ()


def search(question: str, visa: str | None = None, passages=None, limit: int = 6) -> list[dict]:
    """The best passages, best first. Empty when no word of the question appears anywhere."""
    visa = visa or visa_in(question)
    pool = [p for p in (load_index() if passages is None else passages) if not visa or p["visa"] == visa]
    # The heading says what a passage is about, so its words count three times.
    bags = [Counter(words(p["title"]) * 3 + words(p["text"])) for p in pool]
    if not bags:
        return []
    average = sum(sum(b.values()) for b in bags) / len(bags)
    wanted = set(words(question))
    spread = {w: sum(w in b for b in bags) for w in wanted}

    def score(bag: Counter) -> float:
        length = sum(bag.values())
        return sum(math.log(1 + (len(bags) - spread[w] + 0.5) / (spread[w] + 0.5))
                   * bag[w] * 2.2 / (bag[w] + 1.2 * (0.25 + 0.75 * length / average))
                   for w in wanted if bag[w])

    ranked = sorted(((score(bag), i) for i, bag in enumerate(bags)), reverse=True)
    found, per_title = [], Counter()
    for points, i in ranked:
        # One long section must not crowd out everything else.
        if points <= 0 or len(found) == limit or per_title[pool[i]["title"]] == 4:
            continue
        per_title[pool[i]["title"]] += 1
        found.append(pool[i])
    return found
