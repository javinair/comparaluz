"""Fábrica de aplicación Flask para ComparaLuz."""

from __future__ import annotations

from pathlib import Path

from flask import Flask

from .routes import bp
from .store import DataStore


def create_app(
    data_dir: Path | str | None = None,
    config_path: Path | str | None = None,
    allow_omie_network: bool = True,
) -> Flask:
    """Crea y configura la instancia de Flask con su almacén de datos."""
    base_dir = Path(__file__).resolve().parent.parent
    resolved_data_dir = Path(data_dir) if data_dir is not None else base_dir / "data"
    resolved_config_path = Path(config_path) if config_path is not None else base_dir / "config.yaml"

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_AS_ASCII"] = False
    app.extensions["data_store"] = DataStore(
        data_dir=resolved_data_dir,
        config_path=resolved_config_path,
        allow_omie_network=allow_omie_network,
    )
    app.register_blueprint(bp)
    return app
