"""Normalizacion de fechas de auditoria: `created_at` se guarda como naive en UTC."""

from datetime import datetime, timezone

from src.shared.domain.domain_exceptions import ValidationDomainException


def to_naive_utc(value: datetime | None) -> datetime | None:
    """Las fechas con zona horaria se convierten a UTC y se les quita la zona."""
    if value is not None and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def validate_purge_before(before: datetime) -> datetime:
    """Devuelve la fecha limite en UTC naive; no puede ser futura (R-AUD-28)."""
    before_utc = to_naive_utc(before)
    now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    if before_utc is None or before_utc > now_utc:
        raise ValidationDomainException("La fecha limite no puede ser futura")
    return before_utc
