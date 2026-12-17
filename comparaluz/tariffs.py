"""Clasificación de tramos horarios 2.0TD en España."""

from __future__ import annotations

from datetime import date
from functools import lru_cache

import holidays


@lru_cache(maxsize=16)
def _national_holidays_for_year(year: int) -> frozenset[date]:
    """Devuelve los festivos nacionales de España para un año concreto."""
    es_holidays = holidays.country_holidays("ES", years=year)
    return frozenset(es_holidays.keys())


def is_national_holiday(d: date) -> bool:
    """Indica si una fecha es festivo nacional en España."""
    return d in _national_holidays_for_year(d.year)


def get_period(d: date, hour: int) -> str:
    """Devuelve 'P1' (punta), 'P2' (llano) o 'P3' (valle) para fecha y hora (0..23)."""
    if not 0 <= hour <= 23:
        raise ValueError(f"La hora debe estar entre 0 y 23 (recibido: {hour}).")

    # Sábados (5), domingos (6) y festivos nacionales: P3 las 24 horas
    if d.weekday() >= 5 or is_national_holiday(d):
        return "P3"

    if 0 <= hour < 8:
        return "P3"
    if 10 <= hour < 14 or 18 <= hour < 22:
        return "P1"
    return "P2"


def get_day_periods(d: date) -> list[str]:
    """Devuelve la lista de 24 periodos ('P1'/'P2'/'P3') para un día."""
    return [get_period(d, hour) for hour in range(24)]
