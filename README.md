# AI Visa Guide

[![tests](https://github.com/TOMINJOSE88/ai-visa-guide/actions/workflows/tests.yml/badge.svg)](https://github.com/TOMINJOSE88/ai-visa-guide/actions/workflows/tests.yml)

Check the rules for three Australian visas: Temporary Graduate (485), Student (500) and Skilled Independent (189). Every result links
back to the official page or regulation it comes from.

![A 30 second tour: the questions, a 189 points result and the chat](docs/demo.gif)

**The rule that shapes the whole project: Python decides, the AI only explains.**
Eligibility is plain code comparing a person's answers with approved rules. A language model may rewrite the
result in plain English, but it never sees the question "is this person eligible?". The answer is already in
its input, and a guard throws its text away if it cites something it was not given.

> This is a learning project. It checks only the rules listed below. It is not migration advice and not a
> visa decision. For advice on a real case, use a registered migration agent
> ([OMARA register](https://www.mara.gov.au/search-the-register-of-migration-agents/)).

**[Try it online](https://ai-visa-guide.onrender.com)**. It runs on a free host, so the first visit may take about
a minute to wake it up.

## What it does

- A screen that asks **one question at a time**, with a progress bar, buttons or number keys
  for choices, and a way to go back. Questions that cannot matter are skipped, for example the English test
  for a UK passport holder.
- **Skilled Independent (189)**: a points calculator that shows each line of your score, plus age, visa,
  skills assessment, English and occupation rules. You tell it your English level and whether your
  occupation is listed; it does not verify them.
- **Student (500)**: enrolment, English, health cover, money, where you apply, family,
  school age and welfare. What the Department judges, such as the Genuine Student requirement, is listed
  but not checked.
- **Temporary Graduate (485)**, three streams: Post-Higher Education Work, Post-Vocational Education Work and Second
  Post-Higher Education Work.
- A **chat window** on every screen. It searches the saved official pages, and the AI answers from those
  passages only, with links. An answer whose citations or numbers don't match the passages is not shown.
  If the pages don't say, it tells you.
  Follow-up questions work: your last few questions are sent with the new one.
- Common or risky questions get **text written in advance, not AI**: greetings, processing times, document
  lists, "am I eligible?" (which points to the eligibility check), visa refusals, and whether relatives such as
  parents can be included. Typos in key words are corrected first.
- Shows each rule as pass or fail with the reason and a link to its source.
- For each stream you meet, shows a **checklist of documents** you may need, in Home Affairs' own wording.
  A checklist appears only after a person has approved it (`python pipeline/documents.py --approve all`, adding `500` or `189` for those visas).
- Explains each result in plain words, with clickable citations, when an AI key is set. Without a key the
  page shows the rule-by-rule list instead, so it works either way.

![Results, one stream at a time](docs/screenshot-results.png)

![The 189 points calculator](docs/screenshot-points.png)

Processing times come from `gold/processing_times.json`, read by hand from the Home Affairs tool on
20 December 2026 (Australian Government Department of Home Affairs, CC BY 3.0 AU). The chat shows the date
with them and stops repeating them after 45 days.

## How accurate is the chat?

A test of 30 questions with known answers from the official pages, including some it should not be able to
answer. It checks each answer for the key fact.

| Run (20 December 2026) | Correct |
|---|---|
| First run | 24 of 30 ([report](eval/report-before.md)) |
| After fixing the search, the number check and one mistake in the test | 30 of 30 ([report](eval/report.md)) |

This is a small test and one run each. The fixes were made after seeing the first results, so it does not mean
the chat is always right. Five questions were held out from tuning, and they passed both times.

Real use then found a mistake the test had missed: "can I add my partner in 500 visa?" was answered "Yes",
from the list of partner documents, although most student visa applicants can no longer include family. Family
questions now always see the rule on who is allowed, a plain "Yes" to them is not shown, and four such
questions were added to the test.

The test now has 35 questions. A later run reached the free AI key's daily limit, so only 13 ran: all 13 were
correct and 22 were not run ([partial report](eval/report-partial.md)). There is **no full score for the current
chat yet**.

```
python eval/run.py --search-only   # free: does the search find the right text?
python eval/run.py                 # asks the model every question
```

## How it works

```
Home Affairs pages ──► bronze ──► silver ──► gold ──► rules engine ──► API ──► web page
Migration Regulations   raw       clean      approved   Python          FastAPI   plain HTML/JS
                        files     sections   rules      comparisons        │
                                                                           └──► AI explanation (guarded)
```

| Layer | What it holds | Code |
|---|---|---|
| **Bronze** | The pages exactly as fetched, with URL, time and hash | `pipeline/fetch.py` |
| **Silver** | Clean sections and tables, one row per heading | `pipeline/parse.py` |
| **Gold** | 31 rules (17 for 485, 8 for 500, 6 for 189) with value, exceptions, source link, legal reference and the date a human approved them | `gold/*.json`, `pipeline/gold.py` |
| **Engine** | One small function per rule, and `assess()` over all streams | `visa_engine/` |
| **API** | `POST /assess`, `POST /explain`, `POST /ask`, `GET /rules`, `GET /examples`, `GET /health` | `api/` |
| **AI layer** | A model adapter (Groq today), keyword search for the chat, fixed replies, and guards | `llm/` |

### Design decisions

- **Rules are data, checks are code.** The numbers (35, 16 months, 6.5 and so on) live in `gold/485_rules.json`,
  never in the check functions. Approving a changed rule changes behaviour without touching code.
- **A human approves every rule.** `pipeline/gold.py` compares each rule with the newest silver data and reports
  `unchanged`, `CHANGED` or `NOT FOUND`. It only writes an approval when you run `--approve <rule_id>`.
  Unapproved rules are never loaded by the engine. Values that are not on the web pages, such as study months
  and years, were checked against the Migration Regulations 1994 and carry a clause reference.
- **Change detection uses content, not raw HTML.** Raw pages differ on every fetch, so the silver layer
  hashes the extracted sections and skips a page whose sections did not change.
- **The AI is boxed in.** It receives the verdict and each check result, must cite rule ids, and its answer is
  rejected if it cites nothing, cites an id it was not given, or states the wrong verdict. On rejection, or if
  the model is down or rate-limited, the engine's own text is used. Each explanation says which one wrote it.
- **Public-demo safety.** Requests are limited per visitor, and AI use is capped per visitor and overall, so
  one person cannot use up the model quota. Over the AI cap, the page still works with engine text.
  Behind a hosting proxy, set `TRUSTED_PROXY_HOPS` so the real caller is counted and cannot fake the header.

## Run it

You need Python and, optionally, Docker.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
```

Run the tests:

```powershell
python -m pytest -q
```

Start the app, then open <http://127.0.0.1:8000>:

```powershell
python -m uvicorn api.main:app --reload
```

On macOS or Linux, activate with `source .venv/bin/activate` instead.

Or try the engine from the terminal, with no server:

```powershell
python -m visa_engine.cli
```

### Turn on the AI explanations (optional)

1. Make a free API key at [Groq](https://console.groq.com).
2. Copy `.env.example` to `.env` and put the key after `GROQ_API_KEY=`. `.env` is ignored by git.
3. Restart the app.

The default model is `openai/gpt-oss-120b`. Model names change, so if explanations stop being written by the
AI, list the models your key can use and set `GROQ_MODEL` in `.env`.

### Docker

```powershell
docker build -t visa-guide .
docker run -p 8000:8000 --env-file .env visa-guide
```

The image holds only the app (`api`, `visa_engine`, `llm`, `gold`, `web`). It runs as a non-root user and
contains no secrets. Pass the key at run time, as above.

### Settings

All optional, read from the environment or `.env`:

| Name | Default | Meaning |
|---|---|---|
| `LLM_PROVIDER` | `groq` | Which model adapter to use |
| `GROQ_API_KEY` | none | Without it, the engine's own text is used |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Model name |
| `RATE_LIMIT_PER_MINUTE` | 30 | Calls to `/assess` and `/explain` per visitor |
| `AI_PER_VISITOR` / `AI_WINDOW_MINUTES` | 5 / 10 | AI explanations per visitor in that window |
| `AI_PER_MINUTE_TOTAL` | 3 | AI explanations per minute, all visitors together |
| `TRUSTED_PROXY_HOPS` | 0 | Number of proxies in front of the app |
| `PORT` | 8000 | Port inside the container |

### Rebuild the data (optional)

The gold rules are already in the repository, so you do not need this to run the app.

```powershell
python pipeline/fetch.py
python pipeline/parse.py
python pipeline/gold.py

# the student visa
python pipeline/fetch.py 500
python pipeline/parse.py 500
python pipeline/gold.py 500

# skilled independent
python pipeline/fetch.py 189
python pipeline/parse.py 189
python pipeline/gold.py 189

# the text the chat searches (run after any fetch and parse)
python pipeline/qa_index.py
```

`fetch.py` reads only a few public pages, identifies itself honestly, waits between requests, and stops if the site
refuses (HTTP 403). It saves nothing unless every page succeeds.

## Tests

The tests cover the engine at the edges of every rule (exactly 35 and 36, exactly 6 months, exactly 3 years),
all English tests at their minimum and one point below, exceptions, missing data, the API, the request limits,
and the AI guard using a fake model, so they run offline and need no key. The sample people are checked on
several dates, including a leap day. GitHub Actions runs the tests, then builds and starts the Docker image,
on every push. The parser and the change detection in `gold.py` are tested on small made-up pages.

## Limits

- **Only some rules.** A "meets every rule we checked" result is not a visa decision. Health, character,
  and other criteria are not checked. For the 485, the level of your qualification, your current or recent
  Student visa, and earlier visas that block the Second stream are not asked about.
- **Subclasses 485, 500 and 189 only.** 190 is not built. The 500 and 189 rules come from the Home Affairs
  pages alone and have not been checked against the legislation.
- **Rules can go out of date.** Nothing yet warns when a regulation version changes. Run `pipeline/gold.py`
  after a fresh fetch to see changes to web-page values. Values taken from the regulations have no automatic check.
- **The chat can still be wrong.** Its guards check citations and numbers, not whether a sentence is a fair
  reading of the page. The verdicts and pass or fail marks always come from Python, never from the model.
- **The pages were copied once.** Nothing fetches them again or warns when they change, and processing times
  were read by hand.
- **A small daily AI allowance.** The free key allows about 100 AI requests a day. After that, questions that
  need the AI get links to the pages instead. Fixed replies and the eligibility checks keep working.
- **One small server.** It runs on a free host that sleeps when idle, and request counts are kept in memory.

## Layout

```
api/            FastAPI app and request limits
visa_engine/    models, rule loader, checks, assess(), examples, command-line tool
llm/            model adapter, search, fixed replies and the guards
gold/           the approved rules (JSON)
pipeline/       fetch, parse and approve scripts
web/            the page: plain HTML, CSS and JavaScript
tests/          pytest suite
eval/           questions with known answers, and the chat accuracy reports
docs/           screenshots
```

## Sources

Rules come from the Department of Home Affairs visa pages (485, 500 and 189) and the Migration Regulations 1994 (Schedule 1 item
1229 and Schedule 2 Subclass 485). This project is not affiliated with the Department.
