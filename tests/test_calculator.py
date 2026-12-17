from datetime import date
from pathlib import Path

from comparaluz.calculator import calculate_day, calculate_month, calculate_range
from comparaluz.config_loader import daily_power_price, parse_config_text
from comparaluz.parser import load_dataset_from_dir


def test_annual_vs_daily_power_unit():
    assert abs(daily_power_price(0.10, "dia", 2026) - 0.10) < 1e-9
    assert abs(daily_power_price(36.5, "ano", 2026) - 0.10) < 1e-9
    # Año bisiesto 2024 tiene 366 días
    assert abs(daily_power_price(36.6, "ano", 2024) - 0.10) < 1e-9


def test_rd244_vs_virtual_battery_and_taxes(sample_data_dir: Path):
    yaml_cfg = """
contrato:
  potencia_p1_kw: 3.3
  potencia_p2_kw: 3.3
impuestos:
  iee_porcentaje: 5.11269632
  iva_porcentaje: 21.0
companias:
  - nombre: "Con BV"
    actual: true
    unidad_potencia: dia
    potencia_p1: 0.10
    potencia_p2: 0.02
    energia_p1: 0.20
    energia_p2: 0.15
    energia_p3: 0.10
    precio_excedentes: 0.20
    compensacion_sin_tope: true
  - nombre: "Sin BV"
    actual: false
    unidad_potencia: dia
    potencia_p1: 0.10
    potencia_p2: 0.02
    energia_p1: 0.20
    energia_p2: 0.15
    energia_p3: 0.10
    precio_excedentes: 0.20
    compensacion_sin_tope: false
"""
    cfg = parse_config_text(yaml_cfg)
    ds = load_dataset_from_dir(sample_data_dir)

    res = calculate_day(ds, cfg, date(2026, 10, 1))
    by_name = {c["nombre"]: c for c in res["companias"]}

    # 2026-10-01: P2=0.40 kWh, P3=1.20 kWh -> compra = 0.4*0.15 + 1.2*0.10 = 0.18 €
    # Excedentes = 5.90 * 0.20 = 1.18 € (sobran 1.00 € tras compensar 0.18 € de energía)
    # Potencia = 3.3*(0.10+0.02) = 0.396 €
    bv = by_name["Con BV"]
    nobv = by_name["Sin BV"]

    assert abs(bv["sin_impuestos"]["compra_energia"] - 0.18) < 1e-4
    assert abs(bv["sin_impuestos"]["potencia_total"] - 0.396) < 1e-4
    assert abs(bv["sin_impuestos"]["excedentes_bruto"] - 1.18) < 1e-4

    # Con BV: factura 0.00 € y saldo_bv positivo
    assert abs(bv["con_impuestos"]["total"] - 0.0) < 1e-6
    assert bv["con_impuestos"]["saldo_bv"] > 0.4

    # Sin BV (RD 244/2019): solo compensa la energía (0.18 €), paga potencia + impuestos en cascada
    expected_iee = 0.396 * 0.0511269632
    expected_iva = (0.396 + expected_iee) * 0.21
    expected_total_con = 0.396 + expected_iee + expected_iva
    assert abs(nobv["sin_impuestos"]["total"] - 0.396) < 1e-4
    assert abs(nobv["con_impuestos"]["total"] - expected_total_con) < 1e-4
    assert nobv["con_impuestos"]["saldo_bv"] == 0.0

    # El último punto de la serie acumulada diaria coincide exactamente con el total del día
    assert abs(res["series"]["companias"]["Sin BV"]["con_impuestos"]["acumulado"][-1] - nobv["con_impuestos"]["total"]) < 1e-4
    assert abs(res["series"]["companias"]["Con BV"]["con_impuestos"]["acumulado"][-1] - bv["con_impuestos"]["total"]) < 1e-4


def test_range_and_month_endpoints_consistency(sample_data_dir: Path):
    cfg_path = Path(__file__).resolve().parent.parent / "config.yaml"
    from comparaluz.config_loader import load_config

    ds = load_dataset_from_dir(sample_data_dir)
    cfg = load_config(cfg_path)

    r_res = calculate_range(ds, cfg, date(2026, 10, 1), date(2026, 10, 2))
    m_res = calculate_month(ds, cfg, "2026-10")

    assert r_res["resumen"]["dias_con_datos"] == 2
    assert m_res["resumen"]["dias_con_datos"] == 2
    assert m_res["dias_calendario"] == 31
    assert len(m_res["dias_sin_datos"]) == 29

    for c in m_res["companias"]:
        cum_series = m_res["series"]["companias"][c["nombre"]]["con_impuestos"]["acumulado"]
        assert abs(cum_series[-1] - c["con_impuestos"]["total"]) < 1e-4
