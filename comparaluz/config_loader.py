"""Carga y validación de la configuración YAML de ComparaLuz."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class ConfigValidationError(ValueError):
    """Error de validación en config.yaml."""


@dataclass(frozen=True)
class ContractConfig:
    """Potencia contratada en kW para P1 (punta) y P2 (valle)."""

    potencia_p1_kw: float
    potencia_p2_kw: float


@dataclass(frozen=True)
class TaxConfig:
    """Porcentajes configurables de impuestos eléctricos."""

    iee_porcentaje: float
    iva_porcentaje: float


@dataclass(frozen=True)
class CompanyConfig:
    """Tarifa de una comercializadora eléctrica."""

    nombre: str
    potencia_p1: float
    potencia_p2: float
    energia_p1: float
    energia_p2: float
    energia_p3: float
    precio_excedentes: float
    actual: bool = False
    unidad_potencia: str = "dia"
    compensacion_sin_tope: bool = False
    tipo_excedentes: str = "fijo"
    fee_excedentes: float = 0.0
    suelo_excedentes_cero: bool = True


@dataclass(frozen=True)
class AppConfig:
    """Configuración completa de la aplicación."""

    contrato: ContractConfig
    impuestos: TaxConfig
    companias: tuple[CompanyConfig, ...]
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def actual_company(self) -> CompanyConfig:
        """Devuelve la compañía marcada como actual."""
        for company in self.companias:
            if company.actual:
                return company
        return self.companias[0]

    @property
    def has_omie_companies(self) -> bool:
        """Indica si alguna tarifa utiliza compensación indexada a OMIE."""
        return any(c.tipo_excedentes == "omie" for c in self.companias)


def _to_non_negative_float(value: Any, field_name: str) -> float:
    if isinstance(value, bool) or value is None:
        raise ConfigValidationError(f"El campo '{field_name}' debe ser numérico.")
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfigValidationError(
            f"El campo '{field_name}' debe ser numérico (valor recibido: {value!r})."
        ) from exc
    if num < 0:
        raise ConfigValidationError(f"El campo '{field_name}' no puede ser negativo.")
    return num


def _to_bool(value: Any, field_name: str, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in {"true", "si", "sí", "1", "yes"}:
            return True
        if norm in {"false", "no", "0"}:
            return False
    raise ConfigValidationError(f"El campo '{field_name}' debe ser booleano (true/false).")


def _normalize_power_unit(value: Any, company_name: str) -> str:
    if value is None:
        return "dia"
    norm = str(value).strip().lower()
    if norm in {"dia", "día"}:
        return "dia"
    if norm in {"ano", "año"}:
        return "ano"
    raise ConfigValidationError(
        f"La compañía '{company_name}' tiene unidad_potencia inválida ({value!r}); "
        "usa 'dia' o 'ano'."
    )


def _normalize_surplus_type(value: Any, company_name: str) -> str:
    if value is None:
        return "fijo"
    norm = str(value).strip().lower()
    if norm in {"fijo", "omie"}:
        return norm
    raise ConfigValidationError(
        f"La compañía '{company_name}' tiene tipo_excedentes inválido ({value!r}); "
        "usa 'fijo' u 'omie'."
    )


def daily_power_price(price: float, unit: str, year: int) -> float:
    """Convierte un precio de potencia a €/kW·día para un año concreto."""
    if unit == "dia":
        return price
    if unit == "ano":
        days_in_year = 366 if calendar.isleap(year) else 365
        return price / days_in_year
    raise ConfigValidationError(f"Unidad de potencia desconocida: {unit!r}")


def parse_config_text(yaml_text: str) -> AppConfig:
    """Parsea y valida el contenido de un archivo YAML de configuración."""
    try:
        raw = yaml.safe_load(yaml_text)
    except yaml.YAMLError as exc:
        raise ConfigValidationError(f"Error de sintaxis YAML: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigValidationError("El archivo config.yaml debe contener un objeto raíz válido.")

    raw_contract = raw.get("contrato")
    if not isinstance(raw_contract, dict):
        raise ConfigValidationError("Falta la sección 'contrato' en la configuración.")
    contrato = ContractConfig(
        potencia_p1_kw=_to_non_negative_float(
            raw_contract.get("potencia_p1_kw"), "contrato.potencia_p1_kw"
        ),
        potencia_p2_kw=_to_non_negative_float(
            raw_contract.get("potencia_p2_kw"), "contrato.potencia_p2_kw"
        ),
    )

    raw_taxes = raw.get("impuestos")
    if not isinstance(raw_taxes, dict):
        raise ConfigValidationError("Falta la sección 'impuestos' en la configuración.")
    impuestos = TaxConfig(
        iee_porcentaje=_to_non_negative_float(
            raw_taxes.get("iee_porcentaje"), "impuestos.iee_porcentaje"
        ),
        iva_porcentaje=_to_non_negative_float(
            raw_taxes.get("iva_porcentaje"), "impuestos.iva_porcentaje"
        ),
    )

    raw_companies = raw.get("companias")
    if not isinstance(raw_companies, list) or len(raw_companies) == 0:
        raise ConfigValidationError("Debe haber al menos una compañía en 'companias'.")

    companies: list[CompanyConfig] = []
    seen_names: set[str] = set()
    for idx, item in enumerate(raw_companies, start=1):
        if not isinstance(item, dict):
            raise ConfigValidationError(f"La compañía #{idx} debe ser un objeto con sus tarifas.")
        name = str(item.get("nombre", "")).strip()
        if not name:
            raise ConfigValidationError(f"La compañía #{idx} debe incluir un 'nombre' no vacío.")
        if name.lower() in seen_names:
            raise ConfigValidationError(f"Nombre de compañía duplicado: '{name}'.")
        seen_names.add(name.lower())

        companies.append(
            CompanyConfig(
                nombre=name,
                potencia_p1=_to_non_negative_float(item.get("potencia_p1"), f"{name}.potencia_p1"),
                potencia_p2=_to_non_negative_float(item.get("potencia_p2"), f"{name}.potencia_p2"),
                energia_p1=_to_non_negative_float(item.get("energia_p1"), f"{name}.energia_p1"),
                energia_p2=_to_non_negative_float(item.get("energia_p2"), f"{name}.energia_p2"),
                energia_p3=_to_non_negative_float(item.get("energia_p3"), f"{name}.energia_p3"),
                precio_excedentes=_to_non_negative_float(
                    item.get("precio_excedentes", 0.0), f"{name}.precio_excedentes"
                ),
                actual=_to_bool(item.get("actual"), f"{name}.actual", default=False),
                unidad_potencia=_normalize_power_unit(item.get("unidad_potencia"), name),
                compensacion_sin_tope=_to_bool(
                    item.get("compensacion_sin_tope"),
                    f"{name}.compensacion_sin_tope",
                    default=False,
                ),
                tipo_excedentes=_normalize_surplus_type(item.get("tipo_excedentes"), name),
                fee_excedentes=_to_non_negative_float(
                    item.get("fee_excedentes", 0.0), f"{name}.fee_excedentes"
                ),
                suelo_excedentes_cero=_to_bool(
                    item.get("suelo_excedentes_cero"),
                    f"{name}.suelo_excedentes_cero",
                    default=True,
                ),
            )
        )

    warnings: list[str] = []
    actual_indices = [i for i, c in enumerate(companies) if c.actual]
    if len(actual_indices) > 1:
        names = ", ".join(companies[i].nombre for i in actual_indices)
        raise ConfigValidationError(
            f"Solo puede haber una compañía marcada con 'actual: true' (encontradas: {names})."
        )
    if len(actual_indices) == 0:
        first = companies[0]
        companies[0] = CompanyConfig(
            nombre=first.nombre,
            potencia_p1=first.potencia_p1,
            potencia_p2=first.potencia_p2,
            energia_p1=first.energia_p1,
            energia_p2=first.energia_p2,
            energia_p3=first.energia_p3,
            precio_excedentes=first.precio_excedentes,
            actual=True,
            unidad_potencia=first.unidad_potencia,
            compensacion_sin_tope=first.compensacion_sin_tope,
            tipo_excedentes=first.tipo_excedentes,
            fee_excedentes=first.fee_excedentes,
            suelo_excedentes_cero=first.suelo_excedentes_cero,
        )
        warnings.append(
            f"Ninguna compañía tenía 'actual: true'; se toma '{first.nombre}' como referencia."
        )

    return AppConfig(
        contrato=contrato,
        impuestos=impuestos,
        companias=tuple(companies),
        warnings=tuple(warnings),
    )


def load_config(path: Path) -> AppConfig:
    """Carga y valida un archivo config.yaml desde disco."""
    if not path.exists():
        raise ConfigValidationError(f"No se encuentra el archivo de configuración: {path}")
    return parse_config_text(path.read_text(encoding="utf-8"))
