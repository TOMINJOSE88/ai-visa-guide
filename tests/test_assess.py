from datetime import date

from tests.test_checks import make_profile
from visa_engine.assess import assess
from visa_engine.rules import load_rules


def by_stream(profile):
    return {a.stream: a for a in assess(profile, load_rules())}


def test_one_result_per_stream():
    assert set(by_stream(make_profile())) == {
        "post-higher-education-work", "post-vocational-education-work", "second-post-higher-education-work"}


def test_good_profile_is_eligible_everywhere():
    assert all(a.eligible for a in by_stream(make_profile()).values())


def test_failure_in_one_stream_does_not_affect_the_others():
    answers = by_stream(make_profile(skills_assessment_date=None))
    assert answers["post-vocational-education-work"].eligible is False
    assert answers["post-higher-education-work"].eligible is True
    failed = [r.rule_id for r in answers["post-vocational-education-work"].failed]
    assert failed == ["485-pvew-skills-assessment-age"]
