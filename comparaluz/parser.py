"""Lectura y agregación horaria de archivos de consumo del inversor (.xlsx / .csv)."""

from __future__ import annotations

import csv
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import openpyxl

from .tariffs import get_period

SUPPORTED_EXTENSIONS = {".xlsx", ".csv"}


class ParserError(ValueError):
    """Error al leer o interpretar archivos de consumo."""


@dataclass(frozen=True)
class HourlyRecord:
    """Energía importada y exportada en una hora concreta de un día."""

    date: date
    hour: int
    periodo: str
    kwh_importado: float
    kwh_exportado: float


@dataclass(frozen=True)
class DayDataset:
    """Resumen diario y detalle de 24 horas."""

    date: date
    hours: tuple[HourlyRecord, ...]
    kwh_importado: float
    kwh_exportado: float
    kwh_p1: float
    kwh_p2: float
    kwh_p3: float
    sample_count: int
    is_partial: bool
    is_weekend: bool
    is_holiday: bool
    quarter_exportado: tuple[float, ...] = ()


@dataclass(frozen=True)
class EnergyDataset:
    """Conjunto completo de días cargados desde los archivos de datos."""

    days: dict[date, DayDataset]
    available_dates: tuple[date, ...]
    available_months: tuple[str, ...]
    source_files: tuple[str, ...]
    total_rows: int
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class _RawSample:
    timestamp_str: str
    dt: datetime
    cum_exported: float
    cum_imported: float
    source_order: int


def _norm_header(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).replace("\xa0", " ").strip().lower().split())


def _parse_timestamp(value: Any) -> tuple[str, datetime] | None:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S"), value
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            return text, datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(text)
        return text, dt
    except ValueError:
        return None


def _parse_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    # Soportar coma decimal si llega en algún CSV localizado
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _find_columns(rows_iter: Iterable[tuple[Any, ...]]) -> tuple[int, int, int, int] | None:
    """Busca en las primeras 25 filas la fila de cabeceras del inversor."""
    for row_idx, row in enumerate(rows_iter):
        if row_idx >= 25:
            break
        headers = [_norm_header(cell) for cell in row]
        time_col = None
        exp_col = None
        imp_col = None
        for idx, name in enumerate(headers):
            if name in {"update time", "time", "fecha", "fecha y hora"}:
                time_col = idx
            elif "daily exported energy" in name:
                exp_col = idx
            elif "daily imported energy" in name:
                imp_col = idx
        if time_col is not None and exp_col is not None and imp_col is not None:
            return row_idx, time_col, exp_col, imp_col
    return None


def _iter_xlsx_rows(path: Path) -> Iterable[tuple[Any, ...]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        for row in ws.iter_rows(values_only=True):
            yield tuple(row)
    finally:
        wb.close()


def _iter_csv_rows(path: Path) -> Iterable[tuple[Any, ...]]:
    raw_bytes = path.read_bytes()
    text = None
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            text = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ParserError(f"No se pudo decodificar el archivo CSV '{path.name}'.")

    sample_lines = "\n".join(text.splitlines()[:10])
    try:
        dialect = csv.Sniffer().sniff(sample_lines, delimiters=",;\t")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ","

    reader = csv.reader(text.splitlines(), delimiter=delimiter)
    for row in reader:
        yield tuple(row)


def parse_inverter_file(path: Path) -> list[_RawSample]:
    """Lee un archivo .xlsx o .csv del inversor y extrae muestras brutas ordenadas."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        all_rows = list(_iter_xlsx_rows(path))
    elif suffix == ".csv":
        all_rows = list(_iter_csv_rows(path))
    else:
        raise ParserError(f"Formato no soportado para '{path.name}'. Usa .xlsx o .csv.")

    cols = _find_columns(all_rows)
    if cols is None:
        raise ParserError(
            f"No se encontraron las columnas requeridas ('Update Time', "
            f"'Daily exported energy (kWh)', 'Daily imported energy (kWh)') en '{path.name}'."
        )

    header_idx, time_col, exp_col, imp_col = cols
    samples: list[_RawSample] = []
    min_len = max(time_col, exp_col, imp_col) + 1

    for offset, row in enumerate(all_rows[header_idx + 1 :]):
        if len(row) < min_len:
            continue
        parsed_ts = _parse_timestamp(row[time_col])
        if parsed_ts is None:
            continue
        exp_val = _parse_float(row[exp_col])
        imp_val = _parse_float(row[imp_col])
        if exp_val is None or imp_val is None:
            continue
        ts_str, dt = parsed_ts
        samples.append(
            _RawSample(
                timestamp_str=ts_str,
                dt=dt,
                cum_exported=max(0.0, exp_val),
                cum_imported=max(0.0, imp_val),
                source_order=offset,
            )
        )

    return samples


def _compute_counter_deltas(
    values: list[float],
    dts: list[datetime],
    prev_day_last_nonzero: float | None,
) -> list[float]:
    """Convierte una serie diaria acumulativa en incrementos por intervalo."""
    if not values:
        return []

    deltas: list[float] = []
    prev = 0.0
    for idx, curr in enumerate(values):
        if idx == 0:
            # Proteger si la primera lectura (00:00-00:09) arrastra el total del día anterior
            if (
                prev_day_last_nonzero is not None
                and prev_day_last_nonzero > 0
                and dts[0].hour == 0
                and dts[0].minute < 10
                and abs(curr - prev_day_last_nonzero) <= 1e-6
                and len(values) > 1
                and values[1] < curr
            ):
                deltas.append(0.0)
                prev = 0.0
                continue
            deltas.append(max(0.0, curr))
            prev = max(0.0, curr)
            continue

        if curr >= prev:
            deltas.append(curr - prev)
        else:
            # Reseteo inesperado a mitad del día: el nuevo valor representa energía tras resetear
            deltas.append(max(0.0, curr))
        prev = max(0.0, curr)

    return deltas


def build_energy_dataset(
    samples_by_file: list[tuple[str, list[_RawSample]]],
    partial_day_min_samples: int = 200,
) -> EnergyDataset:
    """Deduplica, calcula deltas diarios y agrega por hora y día 2.0TD."""
    from .tariffs import is_national_holiday

    warnings: list[str] = []
    source_files = tuple(name for name, _ in samples_by_file)

    # Ordenar archivos cronológicamente; dentro de cada archivo respetar el orden del inversor
    # (si viniera en orden inverso, invertirlo) para no desordenar horas repetidas en cambio DST.
    ordered_files: list[tuple[str, list[_RawSample]]] = []
    for name, file_samples in samples_by_file:
        if not file_samples:
            continue
        if len(file_samples) >= 2 and (file_samples[0].dt - file_samples[-1].dt).total_seconds() > 7200:
            file_samples = list(reversed(file_samples))
        ordered_files.append((name, file_samples))
    ordered_files.sort(key=lambda item: (item[1][0].dt, item[0]))

    # Deduplicar muestras repetidas entre múltiples archivos respetando el orden cronológico
    deduped: list[_RawSample] = []
    seen_keys: set[tuple[str, float, float]] = set()
    for _, file_samples in ordered_files:
        for sample in file_samples:
            key = (sample.dt.strftime("%Y-%m-%d %H:%M:%S"), sample.cum_imported, sample.cum_exported)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            deduped.append(sample)

    if not deduped:
        return EnergyDataset(
            days={},
            available_dates=(),
            available_months=(),
            source_files=source_files,
            total_rows=0,
            warnings=("No se encontraron registros válidos de consumo en la carpeta de datos.",),
        )

    samples_by_day: dict[date, list[_RawSample]] = defaultdict(list)
    for sample in deduped:
        samples_by_day[sample.dt.date()].append(sample)

    days: dict[date, DayDataset] = {}
    sorted_dates = sorted(samples_by_day.keys())

    prev_imp_nonzero: float | None = None
    prev_exp_nonzero: float | None = None

    for d in sorted_dates:
        day_samples = samples_by_day[d]
        dts = [s.dt for s in day_samples]
        imp_vals = [s.cum_imported for s in day_samples]
        exp_vals = [s.cum_exported for s in day_samples]

        imp_deltas = _compute_counter_deltas(imp_vals, dts, prev_imp_nonzero)
        exp_deltas = _compute_counter_deltas(exp_vals, dts, prev_exp_nonzero)

        hourly_imp = [0.0] * 24
        hourly_exp = [0.0] * 24
        quarter_exp = [0.0] * 96
        for s, d_imp, d_exp in zip(day_samples, imp_deltas, exp_deltas):
            h = s.dt.hour
            q_idx = h * 4 + (s.dt.minute // 15)
            hourly_imp[h] += d_imp
            hourly_exp[h] += d_exp
            quarter_exp[q_idx] += d_exp

        hours: list[HourlyRecord] = []
        p_totals = {"P1": 0.0, "P2": 0.0, "P3": 0.0}
        for h in range(24):
            period = get_period(d, h)
            imp_h = round(hourly_imp[h], 6)
            exp_h = round(hourly_exp[h], 6)
            p_totals[period] += imp_h
            hours.append(
                HourlyRecord(
                    date=d,
                    hour=h,
                    periodo=period,
                    kwh_importado=imp_h,
                    kwh_exportado=exp_h,
                )
            )

        sample_count = len(day_samples)
        is_partial = sample_count < partial_day_min_samples
        if is_partial:
            warnings.append(
                f"El día {d.isoformat()} es parcial ({sample_count} registros; "
                f"un día completo suele tener ~288)."
            )

        days[d] = DayDataset(
            date=d,
            hours=tuple(hours),
            kwh_importado=round(sum(hourly_imp), 6),
            kwh_exportado=round(sum(hourly_exp), 6),
            kwh_p1=round(p_totals["P1"], 6),
            kwh_p2=round(p_totals["P2"], 6),
            kwh_p3=round(p_totals["P3"], 6),
            sample_count=sample_count,
            is_partial=is_partial,
            is_weekend=d.weekday() >= 5,
            is_holiday=is_national_holiday(d),
            quarter_exportado=tuple(round(v, 6) for v in quarter_exp),
        )

        last_imp = next((v for v in reversed(imp_vals) if v > 0), None)
        last_exp = next((v for v in reversed(exp_vals) if v > 0), None)
        prev_imp_nonzero = last_imp
        prev_exp_nonzero = last_exp

    available_months = tuple(sorted({d.strftime("%Y-%m") for d in sorted_dates}))

    return EnergyDataset(
        days=days,
        available_dates=tuple(sorted_dates),
        available_months=available_months,
        source_files=source_files,
        total_rows=len(deduped),
        warnings=tuple(warnings),
    )


def load_dataset_from_dir(data_dir: Path) -> EnergyDataset:
    """Carga todos los .xlsx y .csv presentes en una carpeta de datos."""
    if not data_dir.exists():
        return EnergyDataset(
            days={},
            available_dates=(),
            available_months=(),
            source_files=(),
            total_rows=0,
            warnings=(f"La carpeta de datos '{data_dir}' no existe todavía.",),
        )

    files = sorted(
        p
        for p in data_dir.iterdir()
        if p.is_file() and not p.name.startswith("~$") and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )
    if not files:
        return EnergyDataset(
            days={},
            available_dates=(),
            available_months=(),
            source_files=(),
            total_rows=0,
            warnings=("No hay archivos .xlsx o .csv en la carpeta de datos.",),
        )

    parsed_files: list[tuple[str, list[_RawSample]]] = []
    file_warnings: list[str] = []
    for path in files:
        try:
            parsed_files.append((path.name, parse_inverter_file(path)))
        except ParserError as exc:
            file_warnings.append(str(exc))

    dataset = build_energy_dataset(parsed_files)
    if file_warnings:
        return EnergyDataset(
            days=dataset.days,
            available_dates=dataset.available_dates,
            available_months=dataset.available_months,
            source_files=dataset.source_files,
            total_rows=dataset.total_rows,
            warnings=tuple(file_warnings) + dataset.warnings,
        )
    return dataset
