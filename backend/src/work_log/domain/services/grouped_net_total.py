"""
Total neto de turnos agrupado por trabajador y conjunto de impuestos (R-TAR-27, R-TAR-30).

Movido desde backend/contracts.py (#232). Sin cambio de comportamiento.
"""

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from src.work_log.domain.value_objects.money import safe_decimal


def _extract_snapshot_tax_info(snapshot: Any) -> tuple[bool, tuple[tuple[str, Decimal], ...] | None, Decimal]:
    """Extrae si aplica calculo agrupado por impuestos y su clave canonica a partir de `calculation_snapshot`."""
    if not isinstance(snapshot, dict):
        return False, None, Decimal("0")
    tax_applied = snapshot.get("tax_applied")
    if not isinstance(tax_applied, dict):
        return False, None, Decimal("0")

    rate_applied = snapshot.get("rate_applied")
    metadata = snapshot.get("metadata")
    if isinstance(rate_applied, dict):
        is_gross = bool(rate_applied.get("is_gross", False))
    elif isinstance(metadata, dict):
        is_gross = bool(metadata.get("is_gross", False))
    else:
        is_gross = True

    if not is_gross:
        return False, None, Decimal("0")

    normalized: list[tuple[str, Decimal]] = []
    for key, raw_rate in sorted(tax_applied.items()):
        rate = safe_decimal(raw_rate)
        if rate != Decimal("0"):
            normalized.append((str(key), rate))
    tax_sum = sum((rate for _, rate in normalized), Decimal("0"))
    return True, tuple(normalized), tax_sum


def compute_grouped_net_total(items: Iterable[tuple[Any, Any, Any, Any]]) -> Decimal:
    """Calcula el total neto agrupando por trabajador y conjunto efectivo de impuestos (R-TAR-27, R-TAR-30).

    Cada elemento de `items` es `(user_id, gross_amount, net_amount, calculation_snapshot)`.
    Para turnos con tarifa bruta y `tax_applied` en el snapshot, suma el bruto del grupo
    `(user_id, conjunto_impuestos)`, aplica la retencion una sola vez y redondea con `ROUND_HALF_UP`.
    Para turnos con tarifa neta (R-TAR-13) o sin `tax_applied` en el snapshot, suma `net_amount`.
    """
    gross_groups: dict[tuple[str, tuple[tuple[str, Decimal], ...]], tuple[Decimal, Decimal]] = {}
    fallback_net = Decimal("0")

    for user_id, gross_amount, net_amount, snapshot in items:
        use_grouped, tax_key, tax_sum = _extract_snapshot_tax_info(snapshot)
        if not use_grouped or tax_key is None:
            fallback_net += safe_decimal(net_amount)
            continue

        group_key = (str(user_id), tax_key)
        gross_dec = safe_decimal(gross_amount)
        prev_gross, _ = gross_groups.get(group_key, (Decimal("0"), tax_sum))
        gross_groups[group_key] = (prev_gross + gross_dec, tax_sum)

    total = fallback_net.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if fallback_net else Decimal("0.00")
    for group_gross, tax_sum in gross_groups.values():
        factor = max(Decimal("0"), Decimal("1") - tax_sum)
        group_net = (group_gross * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        total += group_net
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
