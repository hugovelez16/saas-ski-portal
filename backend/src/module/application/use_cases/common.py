"""Mensajes y utilidades compartidos por los casos de uso de modulos y suscripciones (#229)."""

from datetime import UTC, datetime

MSG_MODULE_NOT_FOUND = "Módulo no encontrado."
MSG_COMPANY_NOT_FOUND = "Empresa no encontrada."
MSG_SUBSCRIPTION_NOT_FOUND = "Suscripción no encontrada."
MSG_INACTIVE_MODULE_SUBSCRIBE = "No se puede suscribir un módulo inactivo."
MSG_INACTIVE_MODULE_ACTIVATE = "No se puede activar una suscripción de un módulo inactivo."
MSG_DUPLICATE_LIVE_SUBSCRIPTION = "La empresa ya tiene este modulo activo"
MSG_DUPLICATE_CODE_NAME = "Ya existe un módulo con el código '{code_name}'."

SUBSCRIPTION_CHANGEABLE_FIELDS = ("status", "expires_at", "notes")
MODULE_CHANGEABLE_FIELDS = ("name", "description", "is_active")


def utc_now() -> datetime:
    return datetime.now(UTC)
