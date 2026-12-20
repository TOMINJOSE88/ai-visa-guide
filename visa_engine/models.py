from datetime import date

from pydantic import BaseModel, Field


class Profile(BaseModel):
    age: int = Field(ge=15, le=100)
    passport_country: str
    studied_in_australia: bool
    course_completion_date: date | None = None
    application_date: date | None = None
    study_months: int = Field(ge=0)
    study_academic_years: float | None = None
    english_test: str | None = None  # e.g. "IELTS Academic"
    english_test_date: date | None = None
    english_scores: dict[str, float] = {}  # overall, listening, reading, writing, speaking
    skills_assessment_date: date | None = None
    skills_assessment_expiry: date | None = None
    regional_years: float | None = None
    holds_first_485: bool | None = None  # a first 485 from a stream that allows a second one
    first_485_campus_regional: bool | None = None
    # Exception labels that apply to this person, copied from the rules,
    # e.g. "holds a Hong Kong passport".
    exceptions_claimed: list[str] = []


class CheckResult(BaseModel):
    rule_id: str
    passed: bool
    reason: str


class VisaResult(BaseModel):
    visa: str
    stream: str
    eligible: bool
    results: list[CheckResult]

    @property
    def failed(self) -> list[CheckResult]:
        return [r for r in self.results if not r.passed]


class Rule(BaseModel):
    rule_id: str
    visa: str
    stream: str
    check: str
    operator: str
    value: int | float | dict
    unit: str
    exceptions: list[dict] = []
    conditions: dict = {}
    plain_text: str
    source_url: str
    legal_ref: str
    effective_from: date | None = None
    verified_on: date | None = None
    source_text_sha256: str | None = None
