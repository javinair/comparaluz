"""Rutas HTTP y API REST de ComparaLuz."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, current_app, jsonify, render_template, request

from .calculator import CalculationError, calculate_day, calculate_month, calculate_range
from .config_loader import ConfigValidationError
from .store import DataStore, StorageError

bp = Blueprint("main", __name__)


def _get_store() -> DataStore:
    return current_app.extensions["data_store"]


def _parse_iso_date(value: str | None, param_name: str) -> date:
    if not value:
        raise CalculationError(f"Falta el parámetro obligatorio '{param_name}'.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise CalculationError(
            f"Fecha inválida en '{param_name}' ({value!r}). Usa formato YYYY-MM-DD."
        ) from exc


@bp.get("/health")
def health():
    return jsonify({"status": "ok"}), 200


@bp.get("/")
def index():
    return render_template("index.html")


@bp.get("/api/meta")
def api_meta():
    store = _get_store()
    return jsonify(store.meta_payload())


@bp.get("/api/day")
def api_day():
    store = _get_store()
    if store.config is None:
        return jsonify({"error": store.config_error or "Configuración no disponible."}), 400
    try:
        target = _parse_iso_date(request.args.get("date"), "date")
        result = calculate_day(
            store.dataset,
            store.config,
            target,
            omie_prices=store.omie_prices,
        )
        return jsonify(result)
    except CalculationError as exc:
        return jsonify({"error": str(exc)}), 400


@bp.get("/api/range")
def api_range():
    store = _get_store()
    if store.config is None:
        return jsonify({"error": store.config_error or "Configuración no disponible."}), 400
    try:
        start_d = _parse_iso_date(request.args.get("start"), "start")
        end_d = _parse_iso_date(request.args.get("end"), "end")
        result = calculate_range(
            store.dataset,
            store.config,
            start_d,
            end_d,
            omie_prices=store.omie_prices,
        )
        return jsonify(result)
    except CalculationError as exc:
        return jsonify({"error": str(exc)}), 400


@bp.get("/api/month")
def api_month():
    store = _get_store()
    if store.config is None:
        return jsonify({"error": store.config_error or "Configuración no disponible."}), 400
    month_param = request.args.get("month")
    if not month_param:
        return jsonify({"error": "Falta el parámetro obligatorio 'month' (YYYY-MM)."}), 400
    try:
        result = calculate_month(
            store.dataset,
            store.config,
            month_param,
            omie_prices=store.omie_prices,
        )
        return jsonify(result)
    except CalculationError as exc:
        return jsonify({"error": str(exc)}), 400


@bp.post("/api/upload/data")
def api_upload_data():
    store = _get_store()
    files = request.files.getlist("files")
    if not files and "file" in request.files:
        files = [request.files["file"]]
    replace = request.form.get("replace", "false").strip().lower() in {"true", "1", "si", "yes"}
    try:
        saved = store.save_uploaded_data(files, replace=replace)
        payload = store.meta_payload()
        payload["saved_files"] = saved
        return jsonify(payload)
    except StorageError as exc:
        return jsonify({"error": str(exc)}), 400


@bp.post("/api/upload/config")
def api_upload_config():
    store = _get_store()
    file_obj = request.files.get("file")
    try:
        store.save_uploaded_config(file_obj)
        return jsonify(store.meta_payload())
    except (StorageError, ConfigValidationError) as exc:
        return jsonify({"error": str(exc)}), 400


@bp.post("/api/reload")
def api_reload():
    store = _get_store()
    store.reload()
    return jsonify(store.meta_payload())
