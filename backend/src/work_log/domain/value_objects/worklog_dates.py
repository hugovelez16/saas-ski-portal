"""Rango de fechas valido de un turno (compartido por los esquemas de entrada v1 y v2)."""

from datetime import date, timedelta

MIN_WORKLOG_DATE = date(2000, 1, 1)
MAX_WORKLOG_FUTURE_DAYS = 730


def validate_worklog_dates(start: date | None, end: date | None) -> None:
    """Rango de fechas de un turno: ordenadas y entre 2000-01-01 y hoy + 730 dias."""
    max_date = date.today() + timedelta(days=MAX_WORKLOG_FUTURE_DAYS)
    for value in (start, end):
        if value is not None and not (MIN_WORKLOG_DATE <= value <= max_date):
            raise ValueError(f"Las fechas deben estar entre {MIN_WORKLOG_DATE.isoformat()} y {max_date.isoformat()}")
    if start is not None and end is not None and start > end:
        raise ValueError("start_date no puede ser posterior a end_date")
