"""How often does the chat answer correctly?

    python eval/run.py --search-only     free and instant: does the search find the right text?
    python eval/run.py                   ask the AI every question (about 15 minutes on a free key)

The expected facts are in questions.json, written from the official pages. Results go to report.md.
A simple text check can pass a wrong answer, so read some of the passed ones too.
"""
import argparse
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from llm.adapter import LLMError, get_llm  # noqa: E402
from llm.ask import ask, find  # noqa: E402


def tidy(text: str) -> str:
    """So that 29,710 matches 29710, whatever kind of space or hyphen the model used."""
    text = text.replace("\u2011", "-").replace("\u2019", "'").replace("\u00a0", " ").replace("\u202f", " ")
    return " ".join(re.sub(r"(?<=\d)[, ](?=\d{3}\b)", "", text).split()).lower()


def has_all(patterns: list[str], text: str) -> bool:
    return all(re.search(tidy(p), tidy(text)) for p in patterns)


def found_it(item: dict, passages: list[dict]) -> bool:
    return has_all(item.get("find") or item["must"], " ".join(p["text"] for p in passages))


def grade(item: dict, written_by: str, text: str) -> str:
    """correct, wrong (the AI said something untrue or missed the fact) or no answer (links only)."""
    if written_by == "search":
        return "no answer"
    if item.get("expect_not_found"):
        return "correct" if written_by == "none" else "wrong"
    if written_by == "none":
        return "no answer"
    if any(re.search(p, tidy(text)) for p in item.get("never", [])):
        return "wrong"
    return "correct" if has_all(item["must"], text) else "wrong"


class Watched:
    """Remembers whether the model could not be reached, which is not a wrong answer."""

    def __init__(self, llm):
        self.llm, self.error = llm, None

    def complete(self, system: str, prompt: str) -> str:
        try:
            return self.llm.complete(system, prompt)
        except LLMError as exc:
            self.error = str(exc)
            raise


def score(rows: list[dict]) -> str:
    asked = [r for r in rows if r["result"] != "not run"]
    count = {name: sum(r["result"] == name for r in asked) for name in ("correct", "wrong", "no answer")}
    return (f"{count['correct']} of {len(asked)} correct, {count['wrong']} wrong, "
            f"{count['no answer']} without an answer")


def report(rows: list[dict], model: str) -> str:
    lines = ["# Chat accuracy", "", f"Run on {date.today().isoformat()} with {model}.", ""]
    for name in ("main", "held-out"):
        lines.append(f"- **{name}**: {score([r for r in rows if r['set'] == name])}")
    missed = sum(r["search_found"] is False for r in rows)
    lines += [f"- Search missed the needed text for {missed} questions.",
              f"- Not run because the AI could not be reached: {sum(r['result'] == 'not run' for r in rows)}.",
              "", "| id | question | result | search | answer |", "|---|---|---|---|---|"]
    for r in rows:
        found = {True: "found", False: "missed", None: "-"}[r["search_found"]]
        answer = r["answer"].replace("|", "/")[:200]
        lines.append(f"| {r['id']} | {r['question']} | {r['result']} | {found} | {answer} |")
    return "\n".join(lines) + "\n"


def main():
    args = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    args.add_argument("--search-only", action="store_true")
    args.add_argument("--pause", type=float, default=25, help="seconds between questions, for free limits")
    options = args.parse_args()
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))

    if options.search_only:
        checked = [q for q in questions if not q.get("expect_not_found")]
        missed = [q for q in checked if not found_it(q, find(q["question"], q.get("earlier", []), None, None))]
        for q in missed:
            print("missed", q["id"], q["question"])
        print(f"search found the needed text for {len(checked) - len(missed)} of {len(checked)} questions")
        return

    real = get_llm()
    rows = []
    for number, item in enumerate(questions):
        if number:
            time.sleep(options.pause)
        llm, earlier = Watched(real), item.get("earlier", [])
        answer = ask(item["question"], llm, earlier=earlier)
        passages = find(item["question"], earlier, None, None)
        rows.append({"id": item["id"], "set": item["set"], "question": item["question"],
                     "result": "not run" if llm.error else grade(item, answer.written_by, answer.text),
                     "search_found": None if item.get("expect_not_found") else found_it(item, passages),
                     "answer": answer.text})
        print(item["id"], rows[-1]["result"], flush=True)
        (HERE / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "report.md").write_text(report(rows, getattr(real, "model", "unknown")), encoding="utf-8")
    print((HERE / "report.md").read_text(encoding="utf-8").split("| id |")[0])


if __name__ == "__main__":
    main()
