"""Fábrica de aplicación Flask para ComparaLuz."""

from __future__ import annotations

import hmac
import os
from pathlib import Path

from flask import Flask, Response, request

from .routes import bp
from .store import DataStore


def create_app(
    data_dir: Path | str | None = None,
    config_path: Path | str | None = None,
    allow_omie_network: bool = True,
    auth_user: str | None = None,
    auth_password: str | None = None,
) -> Flask:
    """Crea y configura la instancia de Flask con su almacén de datos."""
    base_dir = Path(__file__).resolve().parent.parent

    env_data_dir = os.environ.get("DATA_DIR", "").strip()
    env_config_path = os.environ.get("CONFIG_PATH", "").strip()

    resolved_data_dir = (
        Path(data_dir)
        if data_dir is not None
        else (Path(env_data_dir) if env_data_dir else base_dir / "data")
    )
    resolved_config_path = (
        Path(config_path)
        if config_path is not None
        else (Path(env_config_path) if env_config_path else base_dir / "config.yaml")
    )

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["JSON_AS_ASCII"] = False
    app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024  # 25 MB

    resolved_user = auth_user if auth_user is not None else os.environ.get("APP_USER", "admin")
    resolved_password = (
        auth_password if auth_password is not None else os.environ.get("APP_PASSWORD", "")
    ).strip()

    if resolved_password:
        @app.before_request
        def _require_basic_auth():
            if request.path == "/health":
                return None
            auth = request.authorization
            if (
                auth is not None
                and auth.type == "basic"
                and auth.username is not None
                and auth.password is not None
                and hmac.compare_digest(auth.username, resolved_user)
                and hmac.compare_digest(auth.password, resolved_password)
            ):
                return None
            return Response(
                "Autenticación requerida para acceder a ComparaLuz.",
                status=401,
                headers={"WWW-Authenticate": 'Basic realm="ComparaLuz"'},
            )

    app.extensions["data_store"] = DataStore(
        data_dir=resolved_data_dir,
        config_path=resolved_config_path,
        allow_omie_network=allow_omie_network,
    )
    app.register_blueprint(bp)
    return app
