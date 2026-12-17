"""Motor de cálculo de costes eléctricos, compensación de excedentes e impuestos."""

from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Any

from .config_loader import AppConfig, CompanyConfig, TaxConfig, daily_power_price
from .parser import DayDataset, EnergyDataset


class CalculationError(ValueError):
    """Error al solicitar cálculos sobre fechas o meses inválidos."""


def _round_money(value: float) -> float:
    return round(value, 4)


def _round_display(value: float) -> float:
    return round(value, 2)


def _energy_price_for_period(company: CompanyConfig, period: str) -> float:
    if period == "P1":
        return company.energia_p1
    if period == "P2":
        return company.energia_p2
    return company.energia_p3


def _day_power_costs(company: CompanyConfig, config: AppConfig, d: date) -> tuple[float, float]:
    p1 = daily_power_price(company.potencia_p1, company.unidad_potencia, d.year) * config.contrato.potencia_p1_kw
    p2 = daily_power_price(company.potencia_p2, company.unidad_potencia, d.year) * config.contrato.potencia_p2_kw
    return p1, p2


def _day_hourly_surplus_eur(
    day: DayDataset,
    company: CompanyConfig,
    omie_prices: dict[date, tuple[float, ...]] | None,
) -> tuple[list[float], bool]:
    """Devuelve la lista de 24 valores horarios de excedentes (€) y si faltaron datos OMIE."""
    if company.tipo_excedentes == "fijo":
        return [h.kwh_exportado * company.precio_excedentes for h in day.hours], False

    q_prices = (omie_prices or {}).get(day.date)
    if q_prices is None or len(q_prices) != 96:
        return [0.0] * 24, True

    quarters_kwh = (
        day.quarter_exportado
        if len(day.quarter_exportado) == 96
        else tuple(h.kwh_exportado / 4.0 for h in day.hours for _ in range(4))
    )

    hourly = [0.0] * 24
    for h in range(24):
        total_h = 0.0
        base_slot = h * 4
        for q in range(4):
            slot = base_slot + q
            p_eff = q_prices[slot] - company.fee_excedentes
            if company.suelo_excedentes_cero:
                p_eff = max(0.0, p_eff)
            total_h += quarters_kwh[slot] * p_eff
        hourly[h] = total_h
    return hourly, False


def _compute_tax_views(
    *,
    potencia_p1: float,
    potencia_p2: float,
    compra_p1: float,
    compra_p2: float,
    compra_p3: float,
    excedentes_bruto: float,
    taxes: TaxConfig,
    compensacion_sin_tope: bool,
) -> dict[str, dict[str, float]]:
    """Calcula el desglose financiero completo sin impuestos y con impuestos."""
    potencia_total = potencia_p1 + potencia_p2
    compra_energia = compra_p1 + compra_p2 + compra_p3
    excedentes_comp_energia = min(compra_energia, excedentes_bruto)
    energia_neta = compra_energia - excedentes_comp_energia
    excedentes_sobrante = excedentes_bruto - excedentes_comp_energia

    base_imponible = potencia_total + energia_neta
    iee = base_imponible * (taxes.iee_porcentaje / 100.0)
    iva = (base_imponible + iee) * (taxes.iva_porcentaje / 100.0)
    impuestos_total = iee + iva
    subtotal_con_impuestos = base_imponible + impuestos_total

    if compensacion_sin_tope:
        bv_sin = min(base_imponible, excedentes_sobrante)
        total_sin = base_imponible - bv_sin
        saldo_bv_sin = excedentes_sobrante - bv_sin

        bv_con = min(subtotal_con_impuestos, excedentes_sobrante)
        total_con = subtotal_con_impuestos - bv_con
        saldo_bv_con = excedentes_sobrante - bv_con

        excedentes_perdidos = 0.0
    else:
        bv_sin = 0.0
        total_sin = base_imponible
        saldo_bv_sin = 0.0

        bv_con = 0.0
        total_con = subtotal_con_impuestos
        saldo_bv_con = 0.0

        excedentes_perdidos = excedentes_sobrante

    common = {
        "compra_p1": _round_money(compra_p1),
        "compra_p2": _round_money(compra_p2),
        "compra_p3": _round_money(compra_p3),
        "compra_energia": _round_money(compra_energia),
        "potencia_p1": _round_money(potencia_p1),
        "potencia_p2": _round_money(potencia_p2),
        "potencia_total": _round_money(potencia_total),
        "excedentes_bruto": _round_money(excedentes_bruto),
        "excedentes_compensados_energia": _round_money(excedentes_comp_energia),
        "energia_neta": _round_money(energia_neta),
        "excedentes_perdidos": _round_money(excedentes_perdidos),
    }

    sin_impuestos = {
        **common,
        "base_imponible": _round_money(base_imponible),
        "iee": 0.0,
        "iva": 0.0,
        "impuestos_total": 0.0,
        "bv_aplicada": _round_money(bv_sin),
        "excedentes_aplicados_total": _round_money(excedentes_comp_energia + bv_sin),
        "saldo_bv": _round_money(saldo_bv_sin),
        "total": _round_money(total_sin),
        "total_redondeado": _round_display(total_sin),
    }

    con_impuestos = {
        **common,
        "base_imponible": _round_money(base_imponible),
        "iee": _round_money(iee),
        "iva": _round_money(iva),
        "impuestos_total": _round_money(impuestos_total),
        "bv_aplicada": _round_money(bv_con),
        "excedentes_aplicados_total": _round_money(excedentes_comp_energia + bv_con),
        "saldo_bv": _round_money(saldo_bv_con),
        "total": _round_money(total_con),
        "total_redondeado": _round_display(total_con),
    }

    return {"sin_impuestos": sin_impuestos, "con_impuestos": con_impuestos}


def _evaluate_days_for_company(
    days_list: list[DayDataset],
    company: CompanyConfig,
    config: AppConfig,
    omie_prices: dict[date, tuple[float, ...]] | None,
) -> dict[str, Any]:
    compra_p1 = 0.0
    compra_p2 = 0.0
    compra_p3 = 0.0
    potencia_p1 = 0.0
    potencia_p2 = 0.0
    kwh_exp = 0.0
    excedentes_bruto = 0.0
    omie_incompleto = False

    for day in days_list:
        compra_p1 += day.kwh_p1 * company.energia_p1
        compra_p2 += day.kwh_p2 * company.energia_p2
        compra_p3 += day.kwh_p3 * company.energia_p3
        p1_d, p2_d = _day_power_costs(company, config, day.date)
        potencia_p1 += p1_d
        potencia_p2 += p2_d
        kwh_exp += day.kwh_exportado
        hourly_exc, missing_omie = _day_hourly_surplus_eur(day, company, omie_prices)
        excedentes_bruto += sum(hourly_exc)
        if missing_omie:
            omie_incompleto = True

    views = _compute_tax_views(
        potencia_p1=potencia_p1,
        potencia_p2=potencia_p2,
        compra_p1=compra_p1,
        compra_p2=compra_p2,
        compra_p3=compra_p3,
        excedentes_bruto=excedentes_bruto,
        taxes=config.impuestos,
        compensacion_sin_tope=company.compensacion_sin_tope,
    )

    avg_exc_price = round(excedentes_bruto / kwh_exp, 4) if kwh_exp > 1e-9 else None

    return {
        "nombre": company.nombre,
        "actual": company.actual,
        "unidad_potencia": company.unidad_potencia,
        "compensacion_sin_tope": company.compensacion_sin_tope,
        "tipo_excedentes": company.tipo_excedentes,
        "fee_excedentes": company.fee_excedentes,
        "suelo_excedentes_cero": company.suelo_excedentes_cero,
        "omie_incompleto": omie_incompleto,
        "precio_excedentes_efectivo": avg_exc_price,
        "tarifas": {
            "potencia_p1": company.potencia_p1,
            "potencia_p2": company.potencia_p2,
            "energia_p1": company.energia_p1,
            "energia_p2": company.energia_p2,
            "energia_p3": company.energia_p3,
            "precio_excedentes": company.precio_excedentes,
        },
        **views,
    }


def _attach_comparisons_and_sort(companies_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    base = next((c for c in companies_results if c["actual"]), companies_results[0])

    for mode in ("sin_impuestos", "con_impuestos"):
        base_total = base[mode]["total"]
        base_bv = base[mode]["saldo_bv"]
        for c in companies_results:
            diff_eur = c[mode]["total"] - base_total
            diff_pct = (diff_eur / base_total * 100.0) if base_total > 1e-9 else None
            c[mode]["diff_eur"] = _round_money(diff_eur)
            c[mode]["diff_pct"] = round(diff_pct, 2) if diff_pct is not None else None
            c[mode]["diff_saldo_bv"] = _round_money(c[mode]["saldo_bv"] - base_bv)

    # Ordenar por coste con impuestos (asc) y mayor saldo BV (desc) en empate
    sorted_results = sorted(
        companies_results,
        key=lambda c: (c["con_impuestos"]["total"], -c["con_impuestos"]["saldo_bv"], not c["actual"]),
    )
    return sorted_results


def _build_summary(days_list: list[DayDataset]) -> dict[str, Any]:
    return {
        "dias_con_datos": len(days_list),
        "kwh_importado": round(sum(d.kwh_importado for d in days_list), 4),
        "kwh_exportado": round(sum(d.kwh_exportado for d in days_list), 4),
        "kwh_p1": round(sum(d.kwh_p1 for d in days_list), 4),
        "kwh_p2": round(sum(d.kwh_p2 for d in days_list), 4),
        "kwh_p3": round(sum(d.kwh_p3 for d in days_list), 4),
        "dias_parciales": [d.date.isoformat() for d in days_list if d.is_partial],
    }


def _build_day_series(
    day: DayDataset,
    config: AppConfig,
    omie_prices: dict[date, tuple[float, ...]] | None,
) -> dict[str, Any]:
    hours_meta = [
        {
            "hora": h.hour,
            "etiqueta": f"{h.hour:02d}:00",
            "periodo": h.periodo,
            "kwh_importado": round(h.kwh_importado, 4),
            "kwh_exportado": round(h.kwh_exportado, 4),
        }
        for h in day.hours
    ]

    companies_series: dict[str, Any] = {}
    for company in config.companias:
        p1_day, p2_day = _day_power_costs(company, config, day.date)
        hourly_exc, _ = _day_hourly_surplus_eur(day, company, omie_prices)
        cum_p1 = 0.0
        cum_p2 = 0.0
        cum_p3 = 0.0
        cum_exp = 0.0

        hourly_sin = []
        hourly_con = []
        cum_sin = []
        cum_con = []

        tax_factor = (1.0 + config.impuestos.iee_porcentaje / 100.0) * (
            1.0 + config.impuestos.iva_porcentaje / 100.0
        )

        for idx, h in enumerate(day.hours):
            price_e = _energy_price_for_period(company, h.periodo)
            buy_h = h.kwh_importado * price_e
            exc_h = hourly_exc[idx]
            net_h = buy_h - exc_h

            hourly_sin.append(
                {
                    "compra": _round_money(buy_h),
                    "excedentes": _round_money(exc_h),
                    "neto": _round_money(net_h),
                }
            )
            hourly_con.append(
                {
                    "compra": _round_money(buy_h * tax_factor),
                    "excedentes": _round_money(exc_h),
                    "neto": _round_money(buy_h * tax_factor - exc_h),
                }
            )

            if h.periodo == "P1":
                cum_p1 += buy_h
            elif h.periodo == "P2":
                cum_p2 += buy_h
            else:
                cum_p3 += buy_h
            cum_exp += exc_h

            views = _compute_tax_views(
                potencia_p1=p1_day,
                potencia_p2=p2_day,
                compra_p1=cum_p1,
                compra_p2=cum_p2,
                compra_p3=cum_p3,
                excedentes_bruto=cum_exp,
                taxes=config.impuestos,
                compensacion_sin_tope=company.compensacion_sin_tope,
            )
            cum_sin.append(views["sin_impuestos"]["total"])
            cum_con.append(views["con_impuestos"]["total"])

        companies_series[company.nombre] = {
            "actual": company.actual,
            "sin_impuestos": {"horario": hourly_sin, "acumulado": cum_sin},
            "con_impuestos": {"horario": hourly_con, "acumulado": cum_con},
        }

    return {"horas": hours_meta, "companias": companies_series}


def _build_multi_day_series(
    days_list: list[DayDataset],
    config: AppConfig,
    omie_prices: dict[date, tuple[float, ...]] | None,
) -> dict[str, Any]:
    days_meta = [
        {
            "fecha": d.date.isoformat(),
            "etiqueta": d.date.strftime("%d/%m"),
            "es_finde": d.is_weekend,
            "es_festivo": d.is_holiday,
            "es_parcial": d.is_partial,
            "kwh_importado": round(d.kwh_importado, 4),
            "kwh_exportado": round(d.kwh_exportado, 4),
        }
        for d in days_list
    ]

    companies_series: dict[str, Any] = {}
    for company in config.companias:
        cum_p1 = 0.0
        cum_p2 = 0.0
        cum_p3 = 0.0
        cum_pot_p1 = 0.0
        cum_pot_p2 = 0.0
        cum_exp = 0.0

        daily_sin = []
        daily_con = []
        cum_sin = []
        cum_con = []

        for day in days_list:
            c_p1 = day.kwh_p1 * company.energia_p1
            c_p2 = day.kwh_p2 * company.energia_p2
            c_p3 = day.kwh_p3 * company.energia_p3
            p1_d, p2_d = _day_power_costs(company, config, day.date)
            hourly_exc, _ = _day_hourly_surplus_eur(day, company, omie_prices)
            exp_d = sum(hourly_exc)

            day_views = _compute_tax_views(
                potencia_p1=p1_d,
                potencia_p2=p2_d,
                compra_p1=c_p1,
                compra_p2=c_p2,
                compra_p3=c_p3,
                excedentes_bruto=exp_d,
                taxes=config.impuestos,
                compensacion_sin_tope=company.compensacion_sin_tope,
            )
            daily_sin.append(day_views["sin_impuestos"]["total"])
            daily_con.append(day_views["con_impuestos"]["total"])

            cum_p1 += c_p1
            cum_p2 += c_p2
            cum_p3 += c_p3
            cum_pot_p1 += p1_d
            cum_pot_p2 += p2_d
            cum_exp += exp_d

            cum_views = _compute_tax_views(
                potencia_p1=cum_pot_p1,
                potencia_p2=cum_pot_p2,
                compra_p1=cum_p1,
                compra_p2=cum_p2,
                compra_p3=cum_p3,
                excedentes_bruto=cum_exp,
                taxes=config.impuestos,
                compensacion_sin_tope=company.compensacion_sin_tope,
            )
            cum_sin.append(cum_views["sin_impuestos"]["total"])
            cum_con.append(cum_views["con_impuestos"]["total"])

        companies_series[company.nombre] = {
            "actual": company.actual,
            "sin_impuestos": {"diario": daily_sin, "acumulado": cum_sin},
            "con_impuestos": {"diario": daily_con, "acumulado": cum_con},
        }

    return {"dias": days_meta, "companias": companies_series}


def calculate_day(
    dataset: EnergyDataset,
    config: AppConfig,
    target_date: date,
    omie_prices: dict[date, tuple[float, ...]] | None = None,
) -> dict[str, Any]:
    """Calcula la comparativa completa para un día concreto."""
    day = dataset.days.get(target_date)
    if day is None:
        raise CalculationError(f"No hay datos disponibles para la fecha {target_date.isoformat()}.")

    companies = _attach_comparisons_and_sort(
        [_evaluate_days_for_company([day], c, config, omie_prices) for c in config.companias]
    )

    return {
        "modo": "day",
        "fecha": target_date.isoformat(),
        "es_finde": day.is_weekend,
        "es_festivo": day.is_holiday,
        "es_parcial": day.is_partial,
        "muestras": day.sample_count,
        "contrato": {
            "potencia_p1_kw": config.contrato.potencia_p1_kw,
            "potencia_p2_kw": config.contrato.potencia_p2_kw,
        },
        "impuestos": {
            "iee_porcentaje": config.impuestos.iee_porcentaje,
            "iva_porcentaje": config.impuestos.iva_porcentaje,
        },
        "resumen": _build_summary([day]),
        "companias": companies,
        "series": _build_day_series(day, config, omie_prices),
    }


def calculate_range(
    dataset: EnergyDataset,
    config: AppConfig,
    start_date: date,
    end_date: date,
    mode_label: str = "range",
    extra_meta: dict[str, Any] | None = None,
    omie_prices: dict[date, tuple[float, ...]] | None = None,
) -> dict[str, Any]:
    """Calcula la comparativa agregada para un rango de fechas [start_date, end_date]."""
    if end_date < start_date:
        raise CalculationError("La fecha de fin no puede ser anterior a la de inicio.")

    days_list = [
        dataset.days[d]
        for d in dataset.available_dates
        if start_date <= d <= end_date
    ]
    if not days_list:
        raise CalculationError(
            f"No hay días con datos entre {start_date.isoformat()} y {end_date.isoformat()}."
        )

    total_calendar_days = (end_date - start_date).days + 1
    missing_days = []
    cur = start_date
    available_set = set(dataset.available_dates)
    while cur <= end_date:
        if cur not in available_set:
            missing_days.append(cur.isoformat())
        cur += timedelta(days=1)

    companies = _attach_comparisons_and_sort(
        [_evaluate_days_for_company(days_list, c, config, omie_prices) for c in config.companias]
    )

    payload: dict[str, Any] = {
        "modo": mode_label,
        "inicio": start_date.isoformat(),
        "fin": end_date.isoformat(),
        "dias_calendario": total_calendar_days,
        "dias_sin_datos": missing_days,
        "contrato": {
            "potencia_p1_kw": config.contrato.potencia_p1_kw,
            "potencia_p2_kw": config.contrato.potencia_p2_kw,
        },
        "impuestos": {
            "iee_porcentaje": config.impuestos.iee_porcentaje,
            "iva_porcentaje": config.impuestos.iva_porcentaje,
        },
        "resumen": _build_summary(days_list),
        "companias": companies,
        "series": _build_multi_day_series(days_list, config, omie_prices),
    }
    if extra_meta:
        payload.update(extra_meta)
    return payload


def calculate_month(
    dataset: EnergyDataset,
    config: AppConfig,
    year_month: str,
    omie_prices: dict[date, tuple[float, ...]] | None = None,
) -> dict[str, Any]:
    """Calcula la comparativa agregada para un mes natural 'YYYY-MM'."""
    try:
        year_str, month_str = year_month.split("-", 1)
        year = int(year_str)
        month = int(month_str)
        last_day = calendar.monthrange(year, month)[1]
    except (ValueError, IndexError) as exc:
        raise CalculationError(f"Formato de mes inválido '{year_month}'. Usa YYYY-MM.") from exc

    start_date = date(year, month, 1)
    end_date = date(year, month, last_day)
    return calculate_range(
        dataset,
        config,
        start_date,
        end_date,
        mode_label="month",
        extra_meta={"mes": f"{year:04d}-{month:02d}"},
        omie_prices=omie_prices,
    )
