from datetime import date

from comparaluz.tariffs import get_day_periods, get_period, is_national_holiday


def test_weekday_periods():
    # 2026-10-01 es jueves laborable
    d = date(2026, 10, 1)
    assert not is_national_holiday(d)
    for h in range(0, 8):
        assert get_period(d, h) == "P3"
    for h in (8, 9, 14, 15, 16, 17, 22, 23):
        assert get_period(d, h) == "P2"
    for h in (10, 11, 12, 13, 18, 19, 20, 21):
        assert get_period(d, h) == "P1"


def test_weekend_all_p3():
    # 2026-10-03 es sábado, 2026-10-04 es domingo
    for d in (date(2026, 10, 3), date(2026, 10, 4)):
        assert get_day_periods(d) == ["P3"] * 24


def test_national_holiday_all_p3():
    # 2026-10-12 es lunes, Fiesta Nacional de España
    d = date(2026, 10, 12)
    assert d.weekday() == 0
    assert is_national_holiday(d)
    assert get_day_periods(d) == ["P3"] * 24
