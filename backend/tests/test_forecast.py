import pytest
from app.routers.budgets import project


@pytest.mark.parametrize("day,expected", [(0, 74300), (1, 74300), (4, 74300), (5, 460660), (31, 74300)])
def test_forecast_starts_on_day_five(day, expected):
    """On 1 January 2027 the live demo warned about almost every budget after one day of spending."""
    assert project(74300, day, 31) == expected


@pytest.mark.parametrize("day,spent,repeated,upcoming,expected", [
    (10, 2_500_000, 2_000_000, 0, 3_550_000),     # rent of 20,000 once, the other 5,000 at its pace
    (10, 500_000, 0, 2_000_000, 3_550_000),       # the same month with the rent still to come
    (1, 2_000_000, 2_000_000, 50_000, 2_050_000),
])
def test_recurring_expenses_are_counted_once(day, spent, repeated, upcoming, expected):
    assert project(spent, day, 31, repeated, upcoming) == expected
