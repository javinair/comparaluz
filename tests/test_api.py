import io
import json
import shutil
from pathlib import Path

from comparaluz import create_app


def _make_test_app(tmp_path: Path, sample_data_dir: Path):
    project_root = Path(__file__).resolve().parent.parent
    omie_cache = sample_data_dir / "omie_cache"
    omie_cache.mkdir(exist_ok=True)
    for iso in ("2026-10-01", "2026-10-02"):
        (omie_cache / f"{iso}.json").write_text(
            json.dumps({"date": iso, "prices": [0.05] * 96}),
            encoding="utf-8",
        )
    cfg_path = tmp_path / "config.yaml"
    shutil.copy(project_root / "config.yaml", cfg_path)
    return create_app(data_dir=sample_data_dir, config_path=cfg_path, allow_omie_network=False), cfg_path


def test_api_endpoints_and_safe_config_upload(tmp_path: Path, sample_data_dir: Path):
    app, cfg_path = _make_test_app(tmp_path, sample_data_dir)
    client = app.test_client()

    # GET /
    r_home = client.get("/")
    assert r_home.status_code == 200
    assert b"ComparaLuz" in r_home.data

    # GET /api/meta
    r_meta = client.get("/api/meta")
    assert r_meta.status_code == 200
    meta = r_meta.get_json()
    assert meta["default_date"] == "2026-10-01"
    assert "2026-10" in meta["available_months"]

    # GET /api/day
    r_day = client.get("/api/day?date=2026-10-01")
    assert r_day.status_code == 200
    day_json = r_day.get_json()
    assert abs(day_json["resumen"]["kwh_importado"] - 1.6) < 1e-6
    assert abs(day_json["resumen"]["kwh_exportado"] - 5.9) < 1e-6

    # GET /api/range y /api/month
    r_range = client.get("/api/range?start=2026-10-01&end=2026-10-02")
    assert r_range.status_code == 200
    r_month = client.get("/api/month?month=2026-10")
    assert r_month.status_code == 200

    # POST /api/upload/config con YAML inválido NO debe corromper el existente
    original_cfg = cfg_path.read_text(encoding="utf-8")
    bad_yaml = io.BytesIO(b"contrato:\n  potencia_p1_kw: -5\n")
    r_bad = client.post(
        "/api/upload/config",
        data={"file": (bad_yaml, "bad.yaml")},
        content_type="multipart/form-data",
    )
    assert r_bad.status_code == 400
    assert cfg_path.read_text(encoding="utf-8") == original_cfg

    # POST /api/upload/data con CSV adicional
    csv_bytes = io.BytesIO(
        b"No.,Update Time,Daily exported energy (kWh),Daily imported energy (kWh)\n"
        b"1,2026-10-03 12:00:00,1.0,0.5\n"
    )
    r_up = client.post(
        "/api/upload/data",
        data={"files": (csv_bytes, "extra.csv"), "replace": "false"},
        content_type="multipart/form-data",
    )
    assert r_up.status_code == 200
    assert "2026-10-03" in r_up.get_json()["available_dates"]

    # POST /api/reload
    r_rel = client.post("/api/reload")
    assert r_rel.status_code == 200
