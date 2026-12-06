"""Fuente de documentacion vacia del asistente (#251). La fuente real la aporta #252."""

from src.assistant.domain.assistant import AssistantRole, KnowledgeSourcePort


class EmptyKnowledgeSource(KnowledgeSourcePort):
    """Siempre devuelve una lista vacia: el asistente responde sin documentacion adicional."""

    def find_relevant(self, question: str, role: AssistantRole) -> list[str]:
        return []
