"""Sample people for the demo page.

Dates are counted back from today, so the windows in the rules (6 months, 12 months,
3 years) always make sense. Tests check that each example gives the result it describes.
"""

from datetime import date

from pydantic import BaseModel

from visa_engine.checks import months_before
from visa_engine.models import Profile

DOCTORAL = "completed a doctoral degree"
UK = "citizen with a valid United Kingdom passport"
HONG_KONG = "holds a Hong Kong passport"


class Example(BaseModel):
    id: str
    title: str
    story: str          # what the example shows, in one or two sentences
    profile: Profile


def examples(today: date | None = None) -> list[Example]:
    today = today or date.today()

    def person(**changes) -> Profile:
        """A recent graduate who meets every rule. Each example changes a little."""
        data = dict(
            age=26, passport_country="India", studied_in_australia=True,
            study_months=24, study_academic_years=2,
            application_date=today, course_completion_date=months_before(today, 2),
            english_test="PTE Academic", english_test_date=months_before(today, 3),
            english_scores=dict(overall=60, listening=45, reading=45, writing=45, speaking=45),
            skills_assessment_date=months_before(today, 12), regional_years=2.5,
            holds_first_485=True, first_485_campus_regional=True,
        )
        data.update(changes)
        return Profile(**data)

    return [
        Example(id="recent-graduate", title="Recent graduate",
                story="Everything is in order, so every stream we check comes out as met.",
                profile=person()),
        Example(id="research-doctorate", title="Age 41 with a research doctorate",
                story="Over the usual age limit of 35. The doctorate helps in the higher-education streams "
                      "but not in the vocational one. Look at the age rule in each stream.",
                profile=person(age=41, exceptions_claimed=[DOCTORAL])),
        Example(id="course-too-old", title="Course finished 8 months ago",
                story="The course must have finished in the 6 months before you apply. Watch the course lane "
                      "on the timeline turn red.",
                profile=person(course_completion_date=months_before(today, 8))),
        Example(id="uk-passport", title="UK passport, no English test",
                story="Citizens of the UK, US, Canada, New Zealand and Ireland don't need an English test.",
                profile=person(english_test=None, english_test_date=None, english_scores={},
                               passport_country="United Kingdom", exceptions_claimed=[UK])),
        Example(id="hong-kong", title="Hong Kong passport, age 45",
                story="Hong Kong passport holders get a higher age limit and lower English scores. "
                      "These PTE scores would fail for anyone else.",
                profile=person(age=45, passport_country="Hong Kong", exceptions_claimed=[HONG_KONG],
                               english_scores=dict(overall=47, listening=33, reading=36, writing=29, speaking=24))),
    ]
