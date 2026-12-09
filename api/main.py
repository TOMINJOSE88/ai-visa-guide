"""The web API for the visa engine.

    uvicorn api.main:app --reload

Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.staticfiles import StaticFiles

from llm.adapter import LLM, LLMError, get_llm
from llm.explain import Explanation, explain
from visa_engine.assess import assess
from visa_engine.models import Profile, Rule, VisaResult
from visa_engine.rules import load_rules

app = FastAPI(title="AI Visa Guide", description="Subclass 485 eligibility checks.")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "approved_rules": len(load_rules())}


@app.get("/rules", response_model=list[Rule])
def rules(stream: str | None = None) -> list[Rule]:
    """The approved rules, with their source links. Optional filter: ?stream=..."""
    found = load_rules()
    return [r for r in found if stream is None or r.stream == stream]


@app.post("/assess", response_model=list[VisaResult])
def assess_profile(profile: Profile) -> list[VisaResult]:
    """Send a profile, get one result per stream. Missing or wrong fields give a 422 error."""
    return assess(profile, load_rules())


class NoLLM:
    """Stands in when no model is set up: the engine's own wording is used."""

    def complete(self, system: str, prompt: str) -> str:
        raise LLMError("no model configured")


def llm_dependency() -> LLM:
    try:
        return get_llm()
    except LLMError:
        return NoLLM()


@app.post("/explain", response_model=list[Explanation])
def explain_profile(profile: Profile, llm: LLM = Depends(llm_dependency)) -> list[Explanation]:
    """Like /assess, plus a plain-words explanation per stream with rule citations."""
    approved = load_rules()
    return [explain(answer, approved, llm) for answer in assess(profile, approved)]


# Last, so the API routes above win. Serves the web page at /.
app.mount("/", StaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")
