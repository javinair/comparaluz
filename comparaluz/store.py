"""Almacén en memoria para datos de consumo y configuración."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Iterable

from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename

from datetime import date

from .config_loader import AppConfig, ConfigValidationError, load_config, parse_config_text
from .omie import OmiePriceProvider
from .parser import EnergyDataset, SUPPORTED_EXTENSIONS, load_dataset_from_dir


class StorageError(ValueError):
    """Error al guardar o recargar archivos de entrada."""


class DataStore:
    """Gestiona la carga en memoria y la persistencia en data/ y config.yaml."""

    def __init__(
        self,
        data_dir: Path,
        config_path: Path,
        allow_omie_network: bool = True,
    ) -> None:
        self.data_dir = Path(data_dir)
        self.config_path = Path(config_path)
        self._lock = threading.RLock()
        self.omie_provider = OmiePriceProvider(
            cache_dir=self.data_dir / "omie_cache",
            allow_network=allow_omie_network,
        )
        self.dataset: EnergyDataset
        self.config: AppConfig | None = None
        self.config_error: str | None = None
        self.omie_prices: dict[date, tuple[float, ...]] = {}
        self.omie_warnings: tuple[str, ...] = ()
        self.reload()

    def _refresh_omie_prices(self) -> None:
        if (
            self.config is not None
            and self.config.has_omie_companies
            and self.dataset.available_dates
        ):
            prices, warns = self.omie_provider.ensure_dates(self.dataset.available_dates)
            self.omie_prices = prices
            self.omie_warnings = tuple(warns)
        else:
            self.omie_prices = {}
            self.omie_warnings = ()

    def reload(self) -> None:
        """Recarga desde disco los archivos de data/ y config.yaml."""
        with self._lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            self.dataset = load_dataset_from_dir(self.data_dir)
            try:
                self.config = load_config(self.config_path)
                self.config_error = None
            except ConfigValidationError as exc:
                self.config_error = str(exc)
            self._refresh_omie_prices()

    def save_uploaded_data(self, files: Iterable[FileStorage], replace: bool = False) -> list[str]:
        """Guarda archivos .xlsx / .csv subidos a data/ y recarga el conjunto en memoria."""
        valid_files: list[tuple[str, FileStorage]] = []
        for f in files:
            if not f or not f.filename:
                continue
            safe_name = secure_filename(f.filename)
            if not safe_name:
                raise StorageError("Nombre de archivo inválido.")
            ext = Path(safe_name).suffix.lower()
            if ext not in SUPPORTED_EXTENSIONS:
                raise StorageError(
                    f"Extensión no permitida para '{f.filename}'. Solo se admiten .xlsx o .csv."
                )
            valid_files.append((safe_name, f))

        if not valid_files:
            raise StorageError("No se seleccionó ningún archivo válido (.xlsx o .csv).")

        with self._lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            if replace:
                for existing in self.data_dir.iterdir():
                    if existing.is_file() and existing.suffix.lower() in SUPPORTED_EXTENSIONS:
                        existing.unlink()

            saved_names: list[str] = []
            for safe_name, f in valid_files:
                dest = self.data_dir / safe_name
                f.save(dest)
                saved_names.append(safe_name)

            self.dataset = load_dataset_from_dir(self.data_dir)
            self._refresh_omie_prices()
            return saved_names

    def save_uploaded_config(self, file_storage: FileStorage) -> AppConfig:
        """Valida un archivo YAML subido antes de sobrescribir config.yaml."""
        if not file_storage or not file_storage.filename:
            raise StorageError("No se seleccionó ningún archivo de configuración.")

        safe_name = secure_filename(file_storage.filename)
        ext = Path(safe_name).suffix.lower()
        if ext not in {".yaml", ".yml"}:
            raise StorageError("El archivo de configuración debe tener extensión .yaml o .yml.")

        raw_bytes = file_storage.read()
        try:
            yaml_text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise StorageError("El archivo YAML debe estar codificado en UTF-8.") from exc

        # Validar antes de tocar el config.yaml existente
        parsed_config = parse_config_text(yaml_text)

        with self._lock:
            self.config_path.write_text(yaml_text, encoding="utf-8")
            self.config = parsed_config
            self.config_error = None
            self._refresh_omie_prices()
            return parsed_config

    def default_date(self) -> str | None:
        """Devuelve el último día completo disponible, o el último disponible si todos son parciales."""
        if not self.dataset.available_dates:
            return None
        for d in reversed(self.dataset.available_dates):
            if not self.dataset.days[d].is_partial:
                return d.isoformat()
        return self.dataset.available_dates[-1].isoformat()

    def meta_payload(self) -> dict:
        """Construye la respuesta JSON para /api/meta."""
        with self._lock:
            warnings = list(self.dataset.warnings)
            if self.config_error:
                warnings.insert(0, f"Error en config.yaml: {self.config_error}")
            elif self.config:
                warnings.extend(self.config.warnings)
            warnings.extend(self.omie_warnings)

            config_dict = None
            if self.config is not None:
                config_dict = {
                    "contrato": {
                        "potencia_p1_kw": self.config.contrato.potencia_p1_kw,
                        "potencia_p2_kw": self.config.contrato.potencia_p2_kw,
                    },
                    "impuestos": {
                        "iee_porcentaje": self.config.impuestos.iee_porcentaje,
                        "iva_porcentaje": self.config.impuestos.iva_porcentaje,
                    },
                    "companias": [
                        {
                            "nombre": c.nombre,
                            "actual": c.actual,
                            "unidad_potencia": c.unidad_potencia,
                            "potencia_p1": c.potencia_p1,
                            "potencia_p2": c.potencia_p2,
                            "energia_p1": c.energia_p1,
                            "energia_p2": c.energia_p2,
                            "energia_p3": c.energia_p3,
                            "precio_excedentes": c.precio_excedentes,
                            "compensacion_sin_tope": c.compensacion_sin_tope,
                            "tipo_excedentes": c.tipo_excedentes,
                            "fee_excedentes": c.fee_excedentes,
                            "suelo_excedentes_cero": c.suelo_excedentes_cero,
                        }
                        for c in self.config.companias
                    ],
                }

            return {
                "available_dates": [d.isoformat() for d in self.dataset.available_dates],
                "partial_dates": [
                    d.isoformat()
                    for d in self.dataset.available_dates
                    if self.dataset.days[d].is_partial
                ],
                "available_months": list(self.dataset.available_months),
                "default_date": self.default_date(),
                "source_files": list(self.dataset.source_files),
                "total_rows": self.dataset.total_rows,
                "omie_cached_days": len(self.omie_prices),
                "config": config_dict,
                "config_error": self.config_error,
                "warnings": warnings,
            }
