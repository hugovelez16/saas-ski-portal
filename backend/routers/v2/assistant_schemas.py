"""Esquemas de la API v2 del asistente de ayuda (#251). Los limites de longitud son parte del contrato."""

from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

MAX_QUESTION_LENGTH = 2000
MAX_TURN_LENGTH = 4000
MAX_HISTORY_TURNS = 10


class AssistantTurnIn(BaseModel):
    """Turno previo de la conversacion. Solo se admiten los roles user y assistant."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_TURN_LENGTH)


class AssistantAskIn(BaseModel):
    """Pregunta al asistente. Los campos extra del cuerpo se ignoran: el rol y el modo de empresa nunca vienen
    del cliente. `device` solo ajusta el recorrido de pantallas que se explica (#621)."""

    question: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_LENGTH),
    ]
    history: list[AssistantTurnIn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    device: Literal["mobile", "desktop"] | None = None


class AssistantAskOut(BaseModel):
    """Respuesta del asistente. `needs_human` indica que el caso se deriva a una persona (#621)."""

    answer: str
    needs_human: bool
