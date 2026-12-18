# AI Visa Guide

[![tests](https://github.com/TOMINJOSE88/ai-visa-guide/actions/workflows/tests.yml/badge.svg)](https://github.com/TOMINJOSE88/ai-visa-guide/actions/workflows/tests.yml)

Check which Australian Temporary Graduate (subclass 485) visa streams a person meets. Every result links
back to the official page or regulation it comes from.

![The question form with example buttons](docs/screenshot-top.png)

**The rule that shapes the whole project: Python decides, the AI only explains.**
Eligibility is plain code comparing a person's answers with approved rules. A language model may rewrite the
result in plain English, but it never sees the question "is this person eligible?". The answer is already in
its input, and a guard throws its text away if it cites something it was not given.

> This is a learning project. It checks only the rules listed below. It is not migration advice and not a
> visa decision. For advice on a real case, use a registered migration agent
> ([OMARA register](https://www.mara.gov.au/search-the-register-of-migration-agents/)).

## What it does

- Asks for age, passport, course dates, English test and scores, skills assessment and regional living.
- Checks **three 485 streams**: Post-Higher Education Work, Post-Vocational Education Work and Second
  Post-Higher Education Work.
- Shows each rule as pass or fail with the reason and a link to its source.
- Draws a **timeline of the person's dates** against the rule windows (6 months for course completion,
  12 months for the English test, 3 years for the skills assessment). Markers slide into place as you type.
- Offers five **sample people** that show how exceptions work, for example a research doctorate raising the age
  limit in some streams but not others.
- Explains each result in plain words, with clickable citations, when an AI key is set. Without a key the
  page shows the rules engine's own text, so it works either way.

| Results with citations | Timeline of dates |
|---|---|
| ![Results](docs/screenshot-results.png) | ![Timeline](docs/screenshot-timeline.png) |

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
| **Gold** | 13 rules with value, exceptions, source link, legal reference and the date a human approved them | `gold/485_rules.json`, `pipeline/gold.py` |
| **Engine** | One small function per rule, and `assess()` over all streams | `visa_engine/` |
| **API** | `POST /assess`, `POST /explain`, `GET /rules`, `GET /examples`, `GET /health` | `api/` |
| **AI layer** | A model adapter (Groq today) and a citation guard | `llm/` |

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
```

`fetch.py` reads four public pages, identifies itself honestly, waits between requests, and stops if the site
refuses (HTTP 403). It saves nothing unless every page succeeds.

## Tests

The tests cover the engine at the edges of every rule (exactly 35 and 36, exactly 6 months, exactly 3 years),
all English tests at their minimum and one point below, exceptions, missing data, the API, the request limits,
and the AI guard using a fake model, so they run offline and need no key. The sample people are checked on
several dates, including a leap day. GitHub Actions runs the tests, then builds and starts the Docker image,
on every push. `pipeline/` is not covered by automated tests yet.

## Limits

- **Only some rules.** A "meets every rule we checked" result is not a visa decision. Health, character,
  registered-course and other criteria are not checked, and the Second stream's requirement to have held an
  earlier 485 visa is not asked about yet.
- **Subclass 485 only.** 189 and 190 are not built.
- **Rules can go out of date.** Nothing yet warns when a regulation version changes. Run `pipeline/gold.py`
  after a fresh fetch to see changes to web-page values. Values taken from the regulations have no automatic check.
- **The AI can still word things badly.** The guard checks citations and the verdict, not every number inside
  a sentence. The verdicts and pass or fail marks always come from Python, never from the model.
- **No deployment yet.** Request counts are kept in memory, which suits one container.

## Layout

```
api/            FastAPI app and request limits
visa_engine/    models, rule loader, checks, assess(), examples, command-line tool
llm/            model adapter and the citation guard
gold/           the approved rules (JSON)
pipeline/       fetch, parse and approve scripts
web/            the page: plain HTML, CSS and JavaScript
tests/          pytest suite
docs/           screenshots
```

## Sources

Rules come from the Department of Home Affairs 485 pages and the Migration Regulations 1994 (Schedule 1 item
1229 and Schedule 2 Subclass 485). This project is not affiliated with the Department.
