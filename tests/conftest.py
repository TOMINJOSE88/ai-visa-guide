import pytest

from api.limits import Limits
from api.main import app


@pytest.fixture(autouse=True)
def fresh_limits():
    """Every test starts with empty counters."""
    app.state.limits = Limits.from_env()
    yield
