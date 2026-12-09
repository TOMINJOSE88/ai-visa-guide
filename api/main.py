"""The web API for the visa engine.

    uvicorn api.main:app --reload

Then open http://127.0.0.1:8000/docs to try it in the browser.
"""

from fastapi import FastAPI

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
