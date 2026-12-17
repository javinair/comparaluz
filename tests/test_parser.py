from datetime import date
from pathlib import Path

from comparaluz.parser import build_energy_dataset, load_dataset_from_dir, parse_inverter_file


def test_real_sample_xlsx_2026_10_01(sample_data_dir: Path):
    dataset = load_dataset_from_dir(sample_data_dir)

    assert date(2026, 10, 1) in dataset.days
    assert date(2026, 10, 2) in dataset.days

    day1 = dataset.days[date(2026, 10, 1)]
    assert day1.sample_count == 288
    assert day1.is_partial is False
    assert abs(day1.kwh_importado - 1.60) < 1e-6
    assert abs(day1.kwh_p1 - 0.00) < 1e-6
    assert abs(day1.kwh_p2 - 0.40) < 1e-6
    assert abs(day1.kwh_p3 - 1.20) < 1e-6
    assert abs(day1.kwh_exportado - 5.90) < 1e-6

    day2 = dataset.days[date(2026, 10, 2)]
    assert day2.sample_count == 10
    assert day2.is_partial is True
    assert abs(day2.kwh_importado - 0.0) < 1e-6


def test_csv_parsing_dst_and_midnight_carryover(tmp_path: Path):
    csv_content = "\n".join(
        [
            '"Inverter SN: TEST123"',
            "No.,Update Time,Daily exported energy (kWh),Daily imported energy (kWh)",
            "1,2026-10-24 23:54:00,2.0,1.5",
            # Falso arrastre a las 00:04 del día siguiente seguido de reseteo a 0
            "2,2026-10-25 00:04:00,2.0,1.5",
            "3,2026-10-25 00:09:00,0.0,0.2",
            # Cambio de hora DST (02:xx dos veces en orden cronológico)
            "4,2026-10-25 02:15:00,0.0,0.5",
            "5,2026-10-25 02:45:00,0.0,0.8",
            "6,2026-10-25 02:15:00,0.0,1.0",
            "7,2026-10-25 02:45:00,0.5,1.2",
        ]
    )
    csv_file = tmp_path / "dst_sample.csv"
    csv_file.write_text(csv_content, encoding="utf-8")

    samples = parse_inverter_file(csv_file)
    dataset = build_energy_dataset([(csv_file.name, samples)])

    d24 = dataset.days[date(2026, 10, 24)]
    assert abs(d24.kwh_importado - 1.5) < 1e-6
    assert abs(d24.kwh_exportado - 2.0) < 1e-6

    d25 = dataset.days[date(2026, 10, 25)]
    # El falso arrastre en 00:04 no debe sumarse; el total del 25 debe ser 1.2 imp y 0.5 exp
    assert abs(d25.kwh_importado - 1.2) < 1e-6
    assert abs(d25.kwh_exportado - 0.5) < 1e-6
    # Hora 02 acumula el tramo original (0.2 -> 0.8 = 0.6) + segundo tramo DST (0.8 -> 1.2 = 0.4) = 1.0
    assert abs(d25.hours[2].kwh_importado - 1.0) < 1e-6
    assert abs(d25.hours[2].kwh_exportado - 0.5) < 1e-6
