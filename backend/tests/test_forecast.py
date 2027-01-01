import pytest
from app.routers.budgets import project


@pytest.mark.parametrize("day,expected", [(0, 74300), (1, 74300), (4, 74300), (5, 460660), (31, 74300)])
def test_forecast_starts_on_day_five(day, expected):
    """On 1 January 2027 the live demo warned about almost every budget after one day of spending."""
    assert project(74300, day, 31) == expected
