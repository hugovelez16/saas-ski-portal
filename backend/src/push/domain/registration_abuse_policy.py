"""Politica de avisos agrupados al PA por abuso de registro, verificacion y reenvio (issue #470). Sin I/O.

Por cada tipo de aviso se cuentan los eventos dentro de la ventana; al alcanzar el umbral se avisa al PA y el
cooldown evita repetir el aviso hasta que caduca. Umbrales: R-ACC-92 (dominio desechable), R-ACC-90 (limite 429)
y R-ACC-85 (verificacion fallida).
"""

from src.push.domain.entities.notification_event import (
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
)

ABUSE_WINDOW_SECONDS = 900
ABUSE_COOLDOWN_SECONDS = 3600

ABUSE_THRESHOLDS: dict[str, int] = {
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED: 5,
    KIND_PA_REGISTER_RATE_LIMITED: 3,
    KIND_PA_VERIFY_EMAIL_ABUSE: 15,
}
