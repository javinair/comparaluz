from datetime import datetime, timedelta
from pathlib import Path

import openpyxl
import pytest


@pytest.fixture()
def sample_data_dir(tmp_path: Path) -> Path:
    """Genera un .xlsx de inversor realista en tmp_path/data sin depender de data/ del usuario."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Hoja1"
    ws.append(
        [
            "Inverter SN: TEST\nReport type: Daily Report\nReporting period: 2026-10-01~2026-10-02",
            None,
            None,
            None,
        ]
    )
    ws.append(["No.", "Update Time", "Daily exported energy (kWh)", "Daily imported energy (kWh)"])

    start_day1 = datetime(2026, 10, 1, 0, 4, 12)
    row_no = 1
    for i in range(288):
        ts = start_day1 + timedelta(minutes=5 * i)
        # P3 (03:00..07:59): 1.20 kWh importado; P2 (08:00..09:59): +0.40 kWh = 1.60 kWh
        if ts.hour < 3:
            cum_imp = 0.0
        elif ts.hour < 8:
            # Sube linealmente hasta 1.20 a las 07:59
            frac = ((ts.hour - 3) * 12 + (ts.minute // 5) + 1) / 60.0
            cum_imp = round(1.20 * frac, 4)
        elif ts.hour < 10:
            # Sube linealmente de 1.20 a 1.60 entre 08:00 y 09:59
            frac = ((ts.hour - 8) * 12 + (ts.minute // 5) + 1) / 24.0
            cum_imp = round(1.20 + 0.40 * frac, 4)
        else:
            cum_imp = 1.60

        # Exportado entre 13:00 y 17:59 hasta 5.90 kWh
        if ts.hour < 13:
            cum_exp = 0.0
        elif ts.hour < 18:
            frac = ((ts.hour - 13) * 12 + (ts.minute // 5) + 1) / 60.0
            cum_exp = round(5.90 * frac, 4)
        else:
            cum_exp = 5.90

        ws.append([row_no, ts.strftime("%Y-%m-%d %H:%M:%S"), cum_exp, cum_imp])
        row_no += 1

    # 2026-10-02: 10 registros parciales con 0.0 / 0.0
    start_day2 = datetime(2026, 10, 2, 0, 4, 27)
    for i in range(10):
        ts = start_day2 + timedelta(minutes=5 * i)
        ws.append([row_no, ts.strftime("%Y-%m-%d %H:%M:%S"), 0.0, 0.0])
        row_no += 1

    wb.save(data_dir / "muestra_inversor.xlsx")
    wb.close()
    return data_dir
