"""Descarga, parseo y caché local de precios OMIE (cuarto-horarios y horarios)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from typing import Iterable

OMIE_URL_TEMPLATE = (
    "https://www.omie.es/es/file-download?parents=marginalpdbc&filename=marginalpdbc_{yyyymmdd}.1"
)


class OmieParseError(ValueError):
    """Error al parsear un fichero MARGINALPDBC de OMIE."""


def _parse_decimal(value: str) -> float:
    text = value.strip().replace(",", ".")
    return float(text)


def parse_marginalpdbc(text: str) -> tuple[float, ...]:
    """Parsea un fichero MARGINALPDBC y devuelve 96 precios en €/kWh (hora*4 + cuarto).

    Columnas esperadas por línea: YYYY;MM;DD;periodo;precio_PT;precio_ES;
    Usa siempre precio_ES (índice 5) dividido entre 1000 (€/MWh -> €/kWh).
    """
    period_prices: dict[int, float] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("MARGINALPDBC") or line.startswith("*"):
            continue
        parts = line.split(";")
        if len(parts) < 6:
            continue
        try:
            period = int(parts[3].strip())
            price_mwh = _parse_decimal(parts[5])
        except ValueError:
            continue
        period_prices[period] = price_mwh / 1000.0

    count = len(period_prices)
    if count == 0:
        raise OmieParseError("El fichero MARGINALPDBC no contiene periodos válidos.")

    slots = [0.0] * 96

    if count == 96:
        for p in range(1, 97):
            slots[p - 1] = period_prices[p]
    elif count == 100:
        # Cambio DST otoño: 02:00-02:59 aparece dos veces (periodos 9..12 y 13..16)
        for p in range(1, 9):
            slots[p - 1] = period_prices[p]
        for q in range(4):
            slots[8 + q] = (period_prices[9 + q] + period_prices[13 + q]) / 2.0
        for p in range(17, 101):
            slots[p - 5] = period_prices[p]
    elif count == 92:
        # Cambio DST primavera: falta 02:00-02:59 (slots 8..11 quedan en 0.0)
        for p in range(1, 9):
            slots[p - 1] = period_prices[p]
        for p in range(9, 93):
            slots[p + 3] = period_prices[p]
    elif count == 24:
        for h in range(24):
            val = period_prices[h + 1]
            for q in range(4):
                slots[h * 4 + q] = val
    elif count == 25:
        # Formato horario legacy DST otoño
        for h in (0, 1):
            for q in range(4):
                slots[h * 4 + q] = period_prices[h + 1]
        h2_avg = (period_prices[3] + period_prices[4]) / 2.0
        for q in range(4):
            slots[8 + q] = h2_avg
        for p in range(5, 26):
            h = p - 2
            val = period_prices[p]
            for q in range(4):
                slots[h * 4 + q] = val
    elif count == 23:
        # Formato horario legacy DST primavera
        for h in (0, 1):
            for q in range(4):
                slots[h * 4 + q] = period_prices[h + 1]
        for p in range(3, 24):
            h = p
            val = period_prices[p]
            for q in range(4):
                slots[h * 4 + q] = val
    else:
        raise OmieParseError(f"Número inesperado de periodos en OMIE: {count}.")

    return tuple(round(v, 6) for v in slots)


class OmiePriceProvider:
    """Proveedor de precios OMIE con caché en memoria y en disco."""

    def __init__(
        self,
        cache_dir: Path,
        allow_network: bool = True,
        timeout: float = 10.0,
    ) -> None:
        self.cache_dir = Path(cache_dir)
        self.allow_network = allow_network
        self.timeout = timeout
        self._lock = threading.RLock()
        self._memory_cache: dict[date, tuple[float, ...]] = {}

    def _cache_file(self, d: date) -> Path:
        return self.cache_dir / f"{d.isoformat()}.json"

    def _read_disk_cache(self, d: date) -> tuple[float, ...] | None:
        path = self._cache_file(d)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            prices = data.get("prices") if isinstance(data, dict) else data
            if isinstance(prices, list) and len(prices) == 96:
                return tuple(float(v) for v in prices)
        except (OSError, ValueError, TypeError):
            return None
        return None

    def _write_disk_cache(self, d: date, prices: tuple[float, ...]) -> None:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        payload = {"date": d.isoformat(), "unit": "EUR/kWh", "prices": list(prices)}
        self._cache_file(d).write_text(json.dumps(payload), encoding="utf-8")

    def _fetch_from_omie(self, d: date) -> tuple[float, ...] | None:
        url = OMIE_URL_TEMPLATE.format(yyyymmdd=d.strftime("%Y%m%d"))
        req = urllib.request.Request(url, headers={"User-Agent": "ComparaLuz/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            return None

        for encoding in ("utf-8", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                text = None
        if not text:
            return None

        try:
            return parse_marginalpdbc(text)
        except OmieParseError:
            return None

    def get_day_prices(self, d: date) -> tuple[float, ...] | None:
        """Obtiene los 96 precios cuarto-horarios de una fecha (caché o red)."""
        with self._lock:
            if d in self._memory_cache:
                return self._memory_cache[d]

        cached = self._read_disk_cache(d)
        if cached is not None:
            with self._lock:
                self._memory_cache[d] = cached
            return cached

        if not self.allow_network:
            return None

        fetched = self._fetch_from_omie(d)
        if fetched is not None:
            with self._lock:
                self._memory_cache[d] = fetched
                try:
                    self._write_disk_cache(d, fetched)
                except OSError:
                    pass
        return fetched

    def ensure_dates(
        self, dates: Iterable[date]
    ) -> tuple[dict[date, tuple[float, ...]], list[str]]:
        """Asegura los precios para las fechas indicadas descargando en paralelo las faltantes."""
        unique_dates = sorted(set(dates))
        result: dict[date, tuple[float, ...]] = {}
        missing: list[date] = []

        for d in unique_dates:
            with self._lock:
                if d in self._memory_cache:
                    result[d] = self._memory_cache[d]
                    continue
            cached = self._read_disk_cache(d)
            if cached is not None:
                with self._lock:
                    self._memory_cache[d] = cached
                result[d] = cached
            else:
                missing.append(d)

        warnings: list[str] = []
        if missing and self.allow_network:
            with ThreadPoolExecutor(max_workers=6) as executor:
                future_map = {executor.submit(self.get_day_prices, d): d for d in missing}
                for future in as_completed(future_map):
                    d = future_map[future]
                    try:
                        prices = future.result()
                    except Exception:
                        prices = None
                    if prices is not None:
                        result[d] = prices
                    else:
                        warnings.append(
                            f"No se pudieron obtener precios OMIE para el {d.isoformat()}."
                        )
        elif missing:
            missing_str = ", ".join(d.isoformat() for d in missing[:5])
            extra = f" (y {len(missing) - 5} más)" if len(missing) > 5 else ""
            warnings.append(
                f"Sin precios OMIE en caché para: {missing_str}{extra}."
            )

        return result, sorted(warnings)
