"""Modelo del asistente de ayuda (#251): rol efectivo, puertos y excepciones.

Sin FastAPI, subprocess, asyncio ni os. La configuracion del proveedor la lee la capa de infraestructura.
Reglas: ADR-0013 (el rol sale de BD y se aplica el menor privilegio).
"""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from src.shared.domain.domain_exceptions import GatewayTimeoutException, ServiceUnavailableException


class AssistantRole(StrEnum):
    """Rol con el que el asistente responde. Los valores coinciden con los de la API."""

    WORKER = "worker"
    MANAGER = "manager"
    PLATFORM_ADMIN = "platform_admin"


class CompanyMode(StrEnum):
    """Tipo de empresa activa del usuario: gestionada (el gestor registra turnos) o autonoma (#621)."""

    MANAGED = "managed"
    AUTONOMOUS = "autonomous"


class Device(StrEnum):
    """Dispositivo desde el que escribe el usuario; cambia el recorrido de pantallas que se explica (#621)."""

    MOBILE = "mobile"
    DESKTOP = "desktop"


@dataclass(frozen=True)
class ConversationTurn:
    """Turno de la conversacion previa. `role` es "user" o "assistant"."""

    role: str
    content: str


@dataclass(frozen=True)
class AssistantReply:
    """Respuesta al usuario. `needs_human` indica que el asistente deriva el caso a una persona (#621)."""

    answer: str
    needs_human: bool


class AssistantPort(ABC):
    """Puerto del proveedor de respuestas (la implementacion real es un adaptador de infraestructura)."""

    @abstractmethod
    async def ask(
        self,
        question: str,
        role: AssistantRole,
        history: list[ConversationTurn],
        context_docs: list[str],
        company_mode: CompanyMode | None = None,
        device: Device | None = None,
    ) -> str:
        """Devuelve la respuesta en texto para la pregunta, el rol, el historial, los documentos, el tipo de
        empresa y el dispositivo dados. `company_mode` y `device` pueden ser None si no se conocen."""


class KnowledgeSourcePort(ABC):
    """Puerto de la fuente de documentacion. La implementacion real llega con #252."""

    @abstractmethod
    def find_relevant(
        self, question: str, role: AssistantRole, previous_questions: Sequence[str] = ()
    ) -> list[str]:
        """Devuelve los fragmentos de documentacion relevantes para la pregunta y el rol.

        `previous_questions` son preguntas anteriores del usuario: dan contexto y pesan menos que la actual.
        Si ningun fragmento es suficientemente relevante devuelve una lista vacia.
        """


def resolve_assistant_role(is_platform_admin: bool, membership_role: str | None) -> AssistantRole:
    """Calcula el rol efectivo del asistente a partir de datos ya leidos de BD.

    El administrador de plataforma siempre es PLATFORM_ADMIN, tenga o no membresia. Si no, solo la
    membresia de gestor da MANAGER; cualquier otro caso (trabajador, sin membresia o valor
    desconocido) da WORKER, el menor privilegio.
    """
    if is_platform_admin:
        return AssistantRole.PLATFORM_ADMIN
    if membership_role == "manager":
        return AssistantRole.MANAGER
    return AssistantRole.WORKER


class AssistantNotConfiguredException(ServiceUnavailableException):
    """Falta o es invalida la configuracion del proveedor del asistente (503)."""


class AssistantUnavailableException(ServiceUnavailableException):
    """El proveedor del asistente fallo: codigo de salida distinto de cero, salida vacia o tope de salida superado (503)."""


class AssistantTimeoutException(GatewayTimeoutException):
    """El proveedor del asistente agoto su tiempo maximo (504)."""
