"""Politica de rafagas de altas publicas para el aviso al PA (issue #469, seccion A). Sin I/O.

Hasta BURST_LIMIT altas en la ventana se avisa una a una; por encima, un unico resumen por ventana y ninguna
notificacion adicional mientras el resumen de la ventana ya se haya enviado.
"""

from datetime import timedelta

BURST_LIMIT = 10
BURST_WINDOW = timedelta(minutes=60)


def decide_registration_notice(recent_count: int, summary_sent_in_window: bool) -> tuple[bool, int | None]:
    """Devuelve (enviar, count). count None indica aviso individual; un entero indica resumen con ese conteo."""
    if recent_count <= BURST_LIMIT:
        return True, None
    if summary_sent_in_window:
        return False, None
    return True, recent_count
