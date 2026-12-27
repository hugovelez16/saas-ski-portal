"""Caso de uso de la pregunta al asistente de ayuda (#251, #621).

El rol sale de datos de BD que llegan ya resueltos (ADR-0013). Al modelo llegan solo el rol, el tipo de
empresa (gestionada o autonoma) y el dispositivo; nunca ids, nombres, correos ni otros datos de empresa.
La respuesta sale sin la marca de persona: si el modelo la puso, o si no hay documentacion, el caso se
marca como `needs_human`.
"""

from src.assistant.domain.assistant import (
    AssistantPort,
    AssistantReply,
    CompanyMode,
    ConversationTurn,
    Device,
    KnowledgeSourcePort,
    resolve_assistant_role,
)
from src.assistant.domain.prompt import FRASE_PERSONA, PERSON_MARK

# Preguntas anteriores del usuario que acompanan a la actual al buscar documentacion (#618).
PREGUNTAS_PREVIAS = 2


def _modo_de_empresa(is_managed: bool | None) -> CompanyMode | None:
    if is_managed is None:
        return None
    return CompanyMode.MANAGED if is_managed else CompanyMode.AUTONOMOUS


class AskAssistantUseCase:
    """Responde una pregunta con el rol efectivo del usuario y la documentacion relevante."""

    def __init__(self, assistant: AssistantPort, knowledge: KnowledgeSourcePort):
        self._assistant = assistant
        self._knowledge = knowledge

    async def execute(
        self,
        *,
        is_platform_admin: bool,
        membership_role: str | None,
        question: str,
        history: list[ConversationTurn],
        is_managed: bool | None = None,
        device: Device | None = None,
    ) -> AssistantReply:
        rol = resolve_assistant_role(is_platform_admin, membership_role)
        # Solo preguntas del usuario: las respuestas del asistente no entran en la busqueda.
        previas = [turno.content for turno in history if turno.role == "user"][-PREGUNTAS_PREVIAS:]
        docs = self._knowledge.find_relevant(question, rol, previas)
        respuesta = await self._assistant.ask(
            question.strip(),
            rol,
            history,
            docs,
            company_mode=_modo_de_empresa(is_managed),
            device=device,
        )
        marcada = PERSON_MARK in respuesta
        texto = respuesta.replace(PERSON_MARK, "").strip()
        if not texto:
            texto = FRASE_PERSONA
        return AssistantReply(answer=texto, needs_human=marcada or not docs)
