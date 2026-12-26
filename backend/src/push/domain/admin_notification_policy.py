"""Politica de avisos al administrador de plataforma (PA), issue #467. Sin I/O: payloads fijos, prioridades,
categorias y reglas de canal (push y correo) segun las preferencias del PA.

El texto de un aviso sale solo de la tabla fija `ADMIN_PAYLOADS` y del numero `count`; nunca de texto libre.
"""

from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences
from src.push.domain.entities.notification_event import (
    KIND_PA_COMPANY_PUSH_FAILURES,
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG,
    KIND_PA_PUSH_LOOP_FAILING,
    KIND_PA_REDIS_UNAVAILABLE,
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED,
    KIND_PA_REGISTER_RATE_LIMITED,
    KIND_PA_SUPPORT_REPORT_CREATED,
    KIND_PA_USER_REGISTERED,
    KIND_PA_VERIFICATION_EMAIL_FAILED,
    KIND_PA_VERIFY_EMAIL_ABUSE,
)
from src.shared.domain.domain_exceptions import ValidationDomainException

PRIORITY_P1 = "P1"
PRIORITY_P2 = "P2"
PRIORITY_P3 = "P3"

KIND_PRIORITY: dict[str, str] = {
    KIND_PA_VERIFICATION_EMAIL_FAILED: PRIORITY_P1,
    KIND_PA_REDIS_UNAVAILABLE: PRIORITY_P1,
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG: PRIORITY_P1,
    KIND_PA_PUSH_LOOP_FAILING: PRIORITY_P1,
    KIND_PA_SUPPORT_REPORT_CREATED: PRIORITY_P2,
    KIND_PA_COMPANY_PUSH_FAILURES: PRIORITY_P2,
    KIND_PA_USER_REGISTERED: PRIORITY_P3,
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED: PRIORITY_P3,
    KIND_PA_REGISTER_RATE_LIMITED: PRIORITY_P3,
    KIND_PA_VERIFY_EMAIL_ABUSE: PRIORITY_P3,
}

CATEGORY_SUPPORT = "support"
CATEGORY_REGISTRATIONS = "registrations"
CATEGORY_OPERATIONAL = "operational"

KIND_CATEGORY: dict[str, str] = {
    KIND_PA_SUPPORT_REPORT_CREATED: CATEGORY_SUPPORT,
    KIND_PA_USER_REGISTERED: CATEGORY_REGISTRATIONS,
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED: CATEGORY_REGISTRATIONS,
    KIND_PA_REGISTER_RATE_LIMITED: CATEGORY_REGISTRATIONS,
    KIND_PA_VERIFY_EMAIL_ABUSE: CATEGORY_REGISTRATIONS,
    KIND_PA_VERIFICATION_EMAIL_FAILED: CATEGORY_OPERATIONAL,
    KIND_PA_REDIS_UNAVAILABLE: CATEGORY_OPERATIONAL,
    KIND_PA_COMPANY_PUSH_FAILURES: CATEGORY_OPERATIONAL,
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG: CATEGORY_OPERATIONAL,
    KIND_PA_PUSH_LOOP_FAILING: CATEGORY_OPERATIONAL,
}

# Interruptor de push de cada categoria en AdminNotificationPreferences.
_CATEGORY_PUSH_FIELD: dict[str, str] = {
    CATEGORY_SUPPORT: "push_support_reports",
    CATEGORY_REGISTRATIONS: "push_registrations",
    CATEGORY_OPERATIONAL: "push_operational_alerts",
}

ADMIN_EMAIL_ACTION_LABEL = "Ver en el panel"

USER_REGISTERED_SUMMARY_BODY = "Se han registrado {n} nuevos usuarios en la ultima hora."

ADMIN_PAYLOADS: dict[str, dict[str, str]] = {
    KIND_PA_SUPPORT_REPORT_CREATED: {
        "title": "Nuevo reporte de soporte",
        "body": "Se ha registrado un nuevo reporte de soporte en la plataforma.",
        "url": "/admin/support-reports",
    },
    KIND_PA_USER_REGISTERED: {
        "title": "Nuevo registro publico",
        "body": "Se ha registrado un nuevo usuario con empresa autonoma.",
        "url": "/admin/users",
    },
    KIND_PA_REGISTER_DISPOSABLE_BLOCKED: {
        "title": "Bloqueo de registro desechable",
        "body": "Se han rechazado {n} intentos de registro o reenvio con dominio desechable en los ultimos 15 minutos.",
        "url": "/admin/audit-logs",
    },
    KIND_PA_REGISTER_RATE_LIMITED: {
        "title": "Limite de registro alcanzado",
        "body": "Se han producido {n} bloqueos 429 por limite de registro o reenvio en los ultimos 15 minutos.",
        "url": "/admin/audit-logs",
    },
    KIND_PA_VERIFY_EMAIL_ABUSE: {
        "title": "Intentos de verificacion fallidos",
        "body": "Se han detectado {n} intentos fallidos de verificacion de correo en los ultimos 15 minutos.",
        "url": "/admin/audit-logs",
    },
    KIND_PA_VERIFICATION_EMAIL_FAILED: {
        "title": "Fallo enviando correo de verificacion",
        "body": "No se pudo enviar un correo de verificacion o reenvio. Revisa la configuracion SMTP.",
        "url": "/admin/users",
    },
    KIND_PA_REDIS_UNAVAILABLE: {
        "title": "Redis no disponible",
        "body": "El servicio Redis no responde o esta en backoff; los limitadores de registro estan cerrando con 503.",
        "url": "/admin/notifications",
    },
    KIND_PA_COMPANY_PUSH_FAILURES: {
        "title": "Fallos de entrega push en empresa",
        "body": "Una empresa acumula {n} fallos de entrega push en la ultima hora.",
        "url": "/admin/notifications",
    },
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG: {
        "title": "Cola de notificaciones acumulada",
        "body": "Hay {n} avisos push pendientes por encima del retraso esperado.",
        "url": "/admin/notifications",
    },
    KIND_PA_PUSH_LOOP_FAILING: {
        "title": "Error en bucle de notificaciones",
        "body": "El bucle periodico de recordatorios y despachos push acumula fallos consecutivos.",
        "url": "/admin/notifications",
    },
}

_MSG_UNKNOWN_KIND = "Tipo de aviso de plataforma no valido"
_MSG_COUNT = "El numero del aviso de plataforma debe ser un entero mayor o igual que 1"


def _checked_count(count: int | None) -> int:
    if count is None or isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise ValidationDomainException(_MSG_COUNT)
    return count


def build_admin_payload(kind: str, count: int | None = None) -> dict[str, str]:
    """Title, body y url del aviso de plataforma. `count` sustituye {n}; en user_registered con 2 o mas usa resumen.

    Lanza `ValidationDomainException` si el kind no es de PA o si falta el count de un kind con {n}.
    """
    if kind not in ADMIN_PAYLOADS:
        raise ValidationDomainException(_MSG_UNKNOWN_KIND)
    fields = ADMIN_PAYLOADS[kind]
    if kind == KIND_PA_USER_REGISTERED and count is not None and _checked_count(count) >= 2:
        body = USER_REGISTERED_SUMMARY_BODY.replace("{n}", str(count))
    elif "{n}" in fields["body"]:
        body = fields["body"].replace("{n}", str(_checked_count(count)))
    else:
        body = fields["body"]
    return {"title": fields["title"], "body": body, "url": fields["url"]}


def ignores_quiet_hours(kind: str) -> bool:
    """Solo los avisos P1 (fallos de infraestructura) se entregan dentro de las horas de silencio."""
    return KIND_PRIORITY.get(kind) == PRIORITY_P1


def admin_push_allowed(prefs: AdminNotificationPreferences | None, kind: str) -> bool:
    """Push del PA: requiere fila de preferencias, push maestro activo y el interruptor de la categoria."""
    if prefs is None or not prefs.push_enabled:
        return False
    field = _CATEGORY_PUSH_FIELD.get(KIND_CATEGORY.get(kind, ""))
    return bool(field and getattr(prefs, field))


def admin_email_wanted(prefs: AdminNotificationPreferences | None, kind: str, *, push_delivered: bool) -> bool:
    """Correo del despacho: solo operativo, con el canal activo; P1 siempre, P2 solo si el push no llego.

    Soporte y registros no generan correo aqui (el correo de soporte lo envia el flujo de soporte).
    """
    if prefs is None:
        prefs = AdminNotificationPreferences(user_id="")
    if KIND_CATEGORY.get(kind) != CATEGORY_OPERATIONAL or not prefs.email_operational_alerts:
        return False
    return KIND_PRIORITY.get(kind) == PRIORITY_P1 or not push_delivered


# Avisos operativos (#471). Sin I/O: los contadores y las consultas viven en push/infrastructure/operational_alerts.
OPERATIONAL_ALERT_COOLDOWN_MINUTES = 30
COMPANY_FAILURE_ALERT_COOLDOWN_MINUTES = 60
COMPANY_FAILURE_WINDOW_MINUTES = 60
COMPANY_FAILURE_CHECK_MINUTES = 5
LOOP_FAILURES_THRESHOLD = 3
REDIS_FAILURES_THRESHOLD = 2
COMPANY_FAILURES_ABSOLUTE = 10
COMPANY_FAILURES_RELATIVE_MIN = 5
COMPANY_FAILURES_RATIO_PERCENT = 30
QUEUE_OVERDUE_MINUTES = 10
QUEUE_SEVERE_MINUTES = 15
QUEUE_OVERDUE_THRESHOLD = 20
QUEUE_SEVERE_THRESHOLD = 5


def company_push_failures_exceeded(sent: int, failed: int) -> bool:
    """Fallos push de una empresa en la ventana: failed >= 10, o failed >= 5 con al menos el 30% de los envios.

    Se compara con enteros (failed * 100 >= 30 * (sent + failed)) para no depender de decimales.
    """
    if failed >= COMPANY_FAILURES_ABSOLUTE:
        return True
    total = sent + failed
    return failed >= COMPANY_FAILURES_RELATIVE_MIN and failed * 100 >= COMPANY_FAILURES_RATIO_PERCENT * total


def queue_backlog_exceeded(overdue: int, severely_overdue: int) -> bool:
    """Cola acumulada: >= 20 avisos vencidos hace 10 min o mas, o >= 5 vencidos hace mas de 15 min."""
    return overdue >= QUEUE_OVERDUE_THRESHOLD or severely_overdue >= QUEUE_SEVERE_THRESHOLD
