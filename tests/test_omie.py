import json
from datetime import date
from pathlib import Path

from comparaluz.calculator import calculate_day
from comparaluz.config_loader import parse_config_text
from comparaluz.omie import OmiePriceProvider, parse_marginalpdbc
from comparaluz.parser import build_energy_dataset, parse_inverter_file


def test_parse_marginalpdbc_96_uses_spain_column():
    lines = ["MARGINALPDBC;"]
    for p in range(1, 97):
        # Columna Portugal (idx 4) = 999, columna España (idx 5) = p €/MWh
        lines.append(f"2026;10;01;{p};999.0;{float(p)};")
    lines.append("*")

    prices = parse_marginalpdbc("\n".join(lines))
    assert len(prices) == 96
    assert abs(prices[0] - 0.001) < 1e-9
    assert abs(prices[95] - 0.096) < 1e-9


def test_parse_marginalpdbc_dst_autumn_and_spring_and_legacy():
    # Otoño (100 periodos): 02:00-02:59 (p=9..12 y 13..16) se promedian en slots 8..11;
    # p=17..100 deben quedar en slots 12..95 (p - 5) sin desplazar las horas solares de la tarde.
    autumn = ["MARGINALPDBC;"]
    for p in range(1, 101):
        val = 100.0 if 9 <= p <= 12 else (200.0 if 13 <= p <= 16 else float(p * 10))
        autumn.append(f"2026;10;25;{p};{val};{val};")
    p_aut = parse_marginalpdbc("\n".join(autumn))
    assert len(p_aut) == 96
    assert abs(p_aut[8] - 0.15) < 1e-9
    # Periodo 53 (12:00 en día de 100 periodos -> slot 48 = 12:00)
    assert abs(p_aut[48] - 0.53) < 1e-9

    # Primavera (92 periodos): 02:00-02:59 falta (slots 8..11 = 0.0); p=9..92 -> slots 12..95
    spring = ["MARGINALPDBC;"]
    for p in range(1, 93):
        spring.append(f"2026;03;29;{p};50.0;{float(p * 10)};")
    p_spr = parse_marginalpdbc("\n".join(spring))
    assert len(p_spr) == 96
    assert p_spr[8] == 0.0
    assert abs(p_spr[12] - 0.09) < 1e-9

    # Legacy 24 horas
    legacy = ["MARGINALPDBC;"] + [f"2024;06;01;{h};10.0;{float(h * 10)};" for h in range(1, 25)]
    p_leg = parse_marginalpdbc("\n".join(legacy))
    assert len(p_leg) == 96
    assert abs(p_leg[0] - 0.01) < 1e-9
    assert abs(p_leg[3] - 0.01) < 1e-9
    assert abs(p_leg[95] - 0.24) < 1e-9


def test_omie_quarter_hour_calculation_floor_and_fee(tmp_path: Path):
    csv_file = tmp_path / "exp.csv"
    csv_file.write_text(
        "\n".join(
            [
                "No.,Update Time,Daily exported energy (kWh),Daily imported energy (kWh)",
                # Hora 12:00-12:14 (cuarto 0 -> slot 48): 1.0 kWh exportado
                "1,2026-10-01 12:05:00,1.0,0.0",
                # Hora 12:15-12:29 (cuarto 1 -> slot 49): +2.0 kWh exportado (con precio OMIE negativo)
                "2,2026-10-01 12:20:00,3.0,0.0",
            ]
        ),
        encoding="utf-8",
    )
    ds = build_energy_dataset([(csv_file.name, parse_inverter_file(csv_file))])

    prices_96 = [0.0] * 96
    prices_96[48] = 0.100  # 100 €/MWh
    prices_96[49] = -0.020  # -20 €/MWh

    cfg = parse_config_text(
        """
contrato:
  potencia_p1_kw: 3.3
  potencia_p2_kw: 3.3
impuestos:
  iee_porcentaje: 5.11269632
  iva_porcentaje: 21.0
companias:
  - nombre: "OMIE Con Suelo y Fee"
    actual: true
    potencia_p1: 0.10
    potencia_p2: 0.05
    energia_p1: 0.20
    energia_p2: 0.15
    energia_p3: 0.10
    tipo_excedentes: omie
    fee_excedentes: 0.01
    suelo_excedentes_cero: true
    compensacion_sin_tope: true
  - nombre: "OMIE Sin Suelo"
    potencia_p1: 0.10
    potencia_p2: 0.05
    energia_p1: 0.20
    energia_p2: 0.15
    energia_p3: 0.10
    tipo_excedentes: omie
    fee_excedentes: 0.01
    suelo_excedentes_cero: false
    compensacion_sin_tope: true
"""
    )

    res = calculate_day(ds, cfg, date(2026, 10, 1), omie_prices={date(2026, 10, 1): tuple(prices_96)})
    by_name = {c["nombre"]: c for c in res["companias"]}

    # Con suelo 0 y fee 0.01: slot 48 -> 1.0 * (0.10 - 0.01) = 0.09; slot 49 -> max(0, -0.03) = 0.0
    c_floor = by_name["OMIE Con Suelo y Fee"]
    assert abs(c_floor["sin_impuestos"]["excedentes_bruto"] - 0.09) < 1e-6
    assert abs(
        res["series"]["companias"]["OMIE Con Suelo y Fee"]["con_impuestos"]["acumulado"][-1]
        - c_floor["con_impuestos"]["total"]
    ) < 1e-4

    # Sin suelo y fee 0.01: slot 48 -> +0.09; slot 49 -> 2.0 * (-0.02 - 0.01) = -0.06 -> neto 0.03
    c_nofloor = by_name["OMIE Sin Suelo"]
    assert abs(c_nofloor["sin_impuestos"]["excedentes_bruto"] - 0.03) < 1e-6


def test_omie_provider_reads_disk_cache_offline(tmp_path: Path):
    cache_dir = tmp_path / "omie_cache"
    cache_dir.mkdir()
    sample = [0.05] * 96
    (cache_dir / "2026-10-01.json").write_text(
        json.dumps({"date": "2026-10-01", "prices": sample}),
        encoding="utf-8",
    )

    provider = OmiePriceProvider(cache_dir=cache_dir, allow_network=False)
    prices_map, warnings = provider.ensure_dates([date(2026, 10, 1), date(2026, 10, 2)])
    assert date(2026, 10, 1) in prices_map
    assert abs(prices_map[date(2026, 10, 1)][0] - 0.05) < 1e-9
    assert date(2026, 10, 2) not in prices_map
    assert len(warnings) == 1
