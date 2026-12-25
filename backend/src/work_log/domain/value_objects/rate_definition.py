"""
Value Object RateDefinition: Define la estructura de tarifa aplicable a un trabajador.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Dict, Optional

from src.work_log.domain.value_objects.money import safe_decimal


@dataclass(frozen=True)
class RateExtra:
    """Extra de la tarifa de un miembro. El modo por unidad lo fija el tipo de turno (R-TAR-17)."""

    name: str
    value: Decimal


@dataclass(frozen=True)
class RateDefinition:
    """Tarifa de un miembro para un tipo de turno.

    Semantica de `is_gross` (P-10, R-TAR-05): True = tarifa bruta, se descuentan del bruto todos los impuestos
    efectivos; False (por defecto) = tarifa neta, no se deduce nada y el bruto devuelto es solo informativo.
    `is_gross` es un ajuste del miembro (columna `company_members.is_gross`), no de cada entrada de
    `rates_config`: llega por el argumento keyword de `from_dict`.
    `tax_overrides` admite claves libres; un valor None equivale a "sin override".
    """

    base_rate: Decimal
    is_gross: bool
    extras: Dict[str, RateExtra] = field(default_factory=dict)
    tax_overrides: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, rate_dict: Optional[Dict[str, Any]] = None, *, is_gross: bool = False) -> "RateDefinition":
        """Construye la tarifa de un miembro.

        `is_gross` viene del miembro (R-TAR-05). Una clave `is_gross` dentro de `rate_dict` se ignora.
        """
        data = rate_dict or {}
        base_rate = safe_decimal(data.get("base_rate", 0))
        is_gross = bool(is_gross)

        extras_dict: Dict[str, RateExtra] = {}
        raw_extras = data.get("extras", {})
        if isinstance(raw_extras, dict):
            for k, v in raw_extras.items():
                if isinstance(v, dict):
                    val = safe_decimal(v.get("value", 0))
                    extras_dict[k] = RateExtra(name=k, value=val)

        return cls(
            base_rate=base_rate,
            is_gross=is_gross,
            extras=extras_dict,
            tax_overrides=data.get("tax_overrides", {}) or {},
        )
