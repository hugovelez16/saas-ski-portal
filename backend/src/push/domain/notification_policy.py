"""Reglas de los avisos de turno (issue #97, F2 push): modos, reintentos, retencion y plantillas.

Las plantillas solo admiten las variables de `ALLOWED_TEMPLATE_VARIABLES` y nunca importes, tarifas ni datos
personales: el texto del aviso sale solo de la plantilla y de esos valores.
"""

import re
from datetime import UTC, datetime, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from src.push.domain.entities.notification_event import (
    KIND_BROADCAST,
    KIND_WORK_LOG_ASSIGNED,
    KIND_WORK_LOG_CANCELLED,
    KIND_WORK_LOG_CHANGED,
)
from src.shared.domain.domain_exceptions import ValidationDomainException

MODE_AUTOMATICO = "automatico"
MODE_MANUAL = "manual"
MODES = (MODE_AUTOMATICO, MODE_MANUAL)

MAX_ATTEMPTS = 3
RETRY_BASE_SECONDS = 2.0
RETENTION_DAYS = 90
CLEANUP_BATCH_SIZE = 500

# Avisos huerfanos (#531): pendientes sin deliver_after. El bucle solo los reintenta tras este margen para no
# pisar el despacho inmediato del alta, y los descarta si llevan mas de ORPHAN_MAX_AGE_HOURS sin enviarse.
ORPHAN_GRACE_MINUTES = 10
ORPHAN_MAX_AGE_HOURS = 24

# Solo estos kinds tienen email de respaldo cuando el usuario no tiene suscripcion activa.
EMAIL_FALLBACK_KINDS = (KIND_WORK_LOG_ASSIGNED, KIND_WORK_LOG_CANCELLED)

# Ruta relativa fija a la que apunta el aviso de turno. Ruta existente del frontend (pagina de listado), valida
# para trabajador y manager. Nunca lleva datos del turno ni URL absoluta.
WORK_LOG_NOTIFICATION_URL = "/list"
# Texto del boton del correo de respaldo de avisos de turno (#467 lo parametriza para el PA).
WORK_LOG_EMAIL_ACTION_LABEL = "Ver turnos"

# Difusiones del manager (issue #98, F3 push). Valores iniciales; la columna title admite 120 y body 500.
MODULE_CODE = "push_notifications"
BROADCAST_TITLE_MAX = 80
BROADCAST_BODY_MAX = 240
BROADCAST_URL = "/dashboard"
BROADCAST_LIMIT_PER_HOUR = 10
BROADCAST_WINDOW_SECONDS = 3600
MSG_BROADCAST_RECIPIENT_NOT_MEMBER = "Todos los destinatarios deben ser miembros activos de la empresa"
MSG_URL_NOT_RELATIVE = "La url del aviso debe ser una ruta relativa del propio sitio, que empiece por '/'"
MSG_BROADCAST_NO_RECIPIENTS = "La difusion no tiene destinatarios activos en la empresa"
MSG_BROADCAST_LIMIT = "Se ha alcanzado el limite de difusiones por hora de esta empresa. Intentalo mas tarde."


def validate_relative_url(url: str) -> None:
    """Solo se admite una ruta relativa del propio origen: empieza por "/", no por "//", sin esquema ni host."""
    if not url.startswith("/") or url.startswith("//") or "\\" in url or any(ord(c) < 32 for c in url):
        raise ValidationDomainException(MSG_URL_NOT_RELATIVE)
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        raise ValidationDomainException(MSG_URL_NOT_RELATIVE)

ALLOWED_TEMPLATE_VARIABLES = ("empresa", "tipo", "fecha_inicio", "fecha_fin")
TEMPLATE_KINDS = (KIND_WORK_LOG_ASSIGNED, KIND_WORK_LOG_CHANGED, KIND_WORK_LOG_CANCELLED)

DEFAULT_TEMPLATES = {
    KIND_WORK_LOG_ASSIGNED: {
        "title": "Nuevo turno en {empresa}",
        "body": "Tienes un turno de {tipo} del {fecha_inicio} al {fecha_fin}.",
    },
    KIND_WORK_LOG_CHANGED: {
        "title": "Turno modificado en {empresa}",
        "body": "Se ha modificado tu turno de {tipo} del {fecha_inicio} al {fecha_fin}.",
    },
    KIND_WORK_LOG_CANCELLED: {
        "title": "Turno anulado en {empresa}",
        "body": "Se ha anulado tu turno de {tipo} del {fecha_inicio} al {fecha_fin}.",
    },
}

_PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
# Importes: simbolo de moneda o palabras que describen dinero o tarifas.
_AMOUNT_WORDS = re.compile(r"€|\b(importes?|tarifas?|eur|euros?)\b", re.IGNORECASE)
_MSG_VARIABLE = "Variable no permitida en la plantilla: {}. Permitidas: empresa, tipo, fecha_inicio, fecha_fin."
_MSG_AMOUNT = "La plantilla no puede incluir importes, tarifas ni moneda."


def validate_templates(templates: dict) -> None:
    """Valida plantillas `{kind: {"title": str, "body": str}}`. Lanza `ValidationDomainException` (422)."""
    for kind_templates in templates.values():
        for text in (kind_templates["title"], kind_templates["body"]):
            for name in _PLACEHOLDER.findall(text):
                if name not in ALLOWED_TEMPLATE_VARIABLES:
                    raise ValidationDomainException(_MSG_VARIABLE.format(name))
            if _AMOUNT_WORDS.search(text):
                raise ValidationDomainException(_MSG_AMOUNT)


def render_template(template: str, values: dict[str, str]) -> str:
    """Sustituye las variables de la plantilla por sus valores. Las variables desconocidas se dejan tal cual."""
    return _PLACEHOLDER.sub(lambda match: str(values.get(match.group(1), match.group(0))), template)


def templates_with_defaults(stored: dict | None) -> dict:
    """Plantillas efectivas: las guardadas por la empresa y, para cada kind sin plantilla, la de por defecto."""
    stored = stored or {}
    return {kind: dict(stored.get(kind) or DEFAULT_TEMPLATES[kind]) for kind in TEMPLATE_KINDS}


# --- Preferencias push, horas de silencio y recordatorio de turno (issue #99) ---

# Recordatorio: un turno que empieza dentro de estos minutos genera un aviso.
REMINDER_MINUTES_BEFORE = 60
# Frecuencia del bucle que genera recordatorios y despacha avisos aplazados.
PENDING_LOOP_INTERVAL_SECONDS = 60
# Antiguedad maxima del latido del bucle para considerarlo a tiempo en /health (margen de 5 veces el intervalo).
PUSH_HEARTBEAT_MAX_AGE_SECONDS = 300
REMINDER_TITLE = "Recordatorio de turno"
REMINDER_BODY = "Tu turno empieza en {minutos} minutos."

_QUIET_HOURS_KEYS = frozenset({"start", "end", "timezone"})
_HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MSG_QUIET_HOURS = (
    "Las horas de silencio deben tener exactamente start, end y timezone, con horas HH:MM validas "
    "(00:00-23:59), inicio distinto del fin y una zona horaria conocida."
)


def _parse_hhmm(value: object) -> time:
    if not isinstance(value, str) or not _HHMM.match(value):
        raise ValidationDomainException(_MSG_QUIET_HOURS)
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def validate_quiet_hours(quiet_hours: dict | None) -> None:
    """Valida las horas de silencio `{start, end, timezone}`. Lanza `ValidationDomainException` (422)."""
    if quiet_hours is None:
        return
    if not isinstance(quiet_hours, dict) or set(quiet_hours) != _QUIET_HOURS_KEYS:
        raise ValidationDomainException(_MSG_QUIET_HOURS)
    start = _parse_hhmm(quiet_hours["start"])
    end = _parse_hhmm(quiet_hours["end"])
    if start == end:
        raise ValidationDomainException(_MSG_QUIET_HOURS)
    try:
        ZoneInfo(quiet_hours["timezone"])
    except (ZoneInfoNotFoundError, ValueError, TypeError) as exc:
        raise ValidationDomainException(_MSG_QUIET_HOURS) from exc


def quiet_window_end(now_utc: datetime, quiet_hours: dict | None) -> datetime | None:
    """Instante UTC en que termina la ventana de silencio que contiene `now_utc`, o None si no hay silencio.

    La ventana se interpreta en la zona de `quiet_hours`, puede cruzar medianoche, incluye el inicio y excluye el
    fin.
    """
    if not quiet_hours:
        return None
    zone = ZoneInfo(quiet_hours["timezone"])
    start = _parse_hhmm(quiet_hours["start"])
    end = _parse_hhmm(quiet_hours["end"])
    local = now_utc.astimezone(zone)
    current = local.time()
    if start < end:
        in_window = start <= current < end
    else:
        in_window = current >= start or current < end
    if not in_window:
        return None
    candidate = datetime.combine(local.date(), end, tzinfo=zone)
    if candidate <= local:
        candidate = datetime.combine(local.date() + timedelta(days=1), end, tzinfo=zone)
    return candidate.astimezone(UTC)


def kind_preference_field(kind: str) -> str:
    """Interruptor de preferencias que decide si un aviso de ese tipo se envia por push."""
    return "push_broadcasts" if kind == KIND_BROADCAST else "push_work_logs"
