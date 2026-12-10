"""Caso de uso de la pregunta al asistente de ayuda (#251).

El rol sale de datos de BD que llegan ya resueltos (ADR-0013). No recibe ni envia ids, nombres,
correos ni datos de empresa.
"""

from src.assistant.domain.assistant import (
    AssistantPort,
    ConversationTurn,
    KnowledgeSourcePort,
    resolve_assistant_role,
)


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
    ) -> str:
        rol = resolve_assistant_role(is_platform_admin, membership_role)
        docs = self._knowledge.find_relevant(question, rol)
        return await self._assistant.ask(question.strip(), rol, history, docs)
