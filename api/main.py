"""The web API for the visa engine.

    uvicorn api.main:app --reload

Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from api.limits import Limits, client_ip
from llm.adapter import LLM, LLMError, get_llm
from llm.ask import Answer, ask
from llm.explain import Explanation, explain
from visa_engine.assess import assess
from visa_engine.documents import Checklist, load_checklists
from visa_engine.examples import Example, examples
from visa_engine.models import Profile, Rule, VisaResult
from visa_engine.rules import load_rules
from visa_engine.skilled import RULES_FILE as SKILLED_RULES, SkilledProfile, points_breakdown
from visa_engine.skilled import assess_skilled
from visa_engine.student import RULES_FILE as STUDENT_RULES, StudentProfile, assess_student

app = FastAPI(title="AI Visa Guide", description="Subclass 485 eligibility checks.")
app.state.limits = Limits.from_env()


def visitor_of(request: Request) -> str:
    return client_ip(request, app.state.limits.proxy_hops)


def enforce_rate_limit(request: Request) -> str:
    """Too many calls from one visitor get a 429 that says when to retry."""
    visitor = visitor_of(request)
    limits = app.state.limits
    if not limits.general.allow(visitor):
        raise HTTPException(status_code=429, detail="Too many requests. Please wait a moment and try again.",
                            headers={"Retry-After": str(limits.general.retry_after(visitor))})
    return visitor


@app.get("/health")
def health() -> dict:
    found = [load_rules(), load_rules(STUDENT_RULES), load_rules(SKILLED_RULES)]
    return {"status": "ok", "approved_rules": sum(map(len, found))}


@app.get("/rules", response_model=list[Rule])
def rules(stream: str | None = None, visa: Literal["485", "500", "189"] = "485") -> list[Rule]:
    """The approved rules, with their source links. Optional filters: ?visa=500 or 189, and ?stream=..."""
    found = load_rules() if visa == "485" else load_rules(STUDENT_RULES if visa == "500" else SKILLED_RULES)
    return [r for r in found if stream is None or r.stream == stream]


@app.get("/documents", response_model=list[Checklist])
def documents() -> list[Checklist]:
    """The approved document checklist for each stream, copied from Home Affairs."""
    return load_checklists()


@app.get("/examples", response_model=list[Example])
def sample_people() -> list[Example]:
    """Sample profiles for the demo page. Dates are relative to today."""
    return examples()


@app.post("/assess", response_model=list[VisaResult])
def assess_profile(profile: Profile, visitor: str = Depends(enforce_rate_limit)) -> list[VisaResult]:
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
def explain_profile(profile: Profile, visitor: str = Depends(enforce_rate_limit),
                    llm: LLM = Depends(llm_dependency)) -> list[Explanation]:
    """Like /assess, plus a plain-words explanation per stream with rule citations.

    If this visitor, or everyone together, has used up the AI allowance, the engine's own text is used.
    """
    if not app.state.limits.ai_allowed(visitor):
        llm = NoLLM()
    approved = load_rules()
    return [explain(answer, approved, llm) for answer in assess(profile, approved)]


@app.post("/assess/student", response_model=VisaResult)
def assess_student_profile(profile: StudentProfile, visitor: str = Depends(enforce_rate_limit)) -> VisaResult:
    """The student visa (subclass 500): one result."""
    return assess_student(profile)


@app.post("/explain/student", response_model=Explanation)
def explain_student_profile(profile: StudentProfile, visitor: str = Depends(enforce_rate_limit),
                            llm: LLM = Depends(llm_dependency)) -> Explanation:
    if not app.state.limits.ai_allowed(visitor):
        llm = NoLLM()
    return explain(assess_student(profile), load_rules(STUDENT_RULES), llm)


class SkilledResult(VisaResult):
    points: dict[str, int]
    pass_mark: int | None


@app.post("/assess/skilled", response_model=SkilledResult)
def assess_skilled_profile(profile: SkilledProfile, visitor: str = Depends(enforce_rate_limit)) -> SkilledResult:
    """The skilled independent visa (subclass 189): each rule, and the points line by line."""
    approved = load_rules(SKILLED_RULES)
    points_rule = next((r for r in approved if r.check == "skilled_points"), None)
    return SkilledResult(**assess_skilled(profile, approved).model_dump(),
                         points=points_breakdown(profile, points_rule) if points_rule else {},
                         pass_mark=points_rule.value["pass_mark"] if points_rule else None)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=300)
    visa: Literal["485", "500", "189"] | None = None
    earlier: list[Annotated[str, Field(max_length=300)]] = Field(default=[], max_length=3)


@app.post("/ask", response_model=Answer)
def ask_question(asked: Question, visitor: str = Depends(enforce_rate_limit),
                 llm: LLM = Depends(llm_dependency)) -> Answer:
    """A typed question, answered from the official pages with links. It never decides eligibility."""
    if not app.state.limits.ai_allowed(visitor):
        llm = NoLLM()
    return ask(asked.question, llm, asked.visa, earlier=asked.earlier)


class FreshStaticFiles(StaticFiles):
    """Browsers must check for a newer file each time, so an updated page shows at once."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


# Last, so the API routes above win. Serves the web page at /.
app.mount("/", FreshStaticFiles(directory=Path(__file__).resolve().parent.parent / "web", html=True), name="web")
