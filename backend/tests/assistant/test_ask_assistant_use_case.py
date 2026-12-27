"""Caso de uso AskAssistantUseCase (#251): rol derivado de BD y sin datos de empresa ni de usuario.

Reglas: ADR-0013 (rol desde BD, R-ACC-02 y R-ACC-03).
"""

import inspect

import pytest
from src.assistant.application.ask_assistant import AskAssistantUseCase
from src.assistant.domain.assistant import (
    AssistantPort,
    AssistantRole,
    AssistantUnavailableException,
    ConversationTurn,
    KnowledgeSourcePort,
)


class FakeAssistant(AssistantPort):
    """Doble del puerto: guarda la ultima llamada y devuelve una respuesta fija."""

    def __init__(self, respuesta: str = "respuesta de prueba"):
        self.respuesta = respuesta
        self.llamadas: list[dict] = []

    async def ask(self, question, role, history, context_docs):
        self.llamadas.append(
            {"question": question, "role": role, "history": history, "context_docs": context_docs}
        )
        return self.respuesta


class FakeKnowledge(KnowledgeSourcePort):
    """Doble de la fuente de conocimiento: devuelve documentos fijos y guarda los argumentos."""

    def __init__(self, documentos: list[str] | None = None):
        self.documentos = documentos or []
        self.llamadas: list[tuple[str, AssistantRole]] = []

    def find_relevant(self, question, role, previous_questions=()):
        self.llamadas.append((question, role))
        return self.documentos


class FakeAssistantUnavailable(AssistantPort):
    """Proveedor caido: cualquier llamada lanza la excepcion de no disponible."""

    async def ask(self, question, role, history, context_docs):
        raise AssistantUnavailableException("El asistente no esta disponible en este momento")


def _caso_de_uso(respuesta="respuesta de prueba", documentos=None):
    assistant = FakeAssistant(respuesta)
    knowledge = FakeKnowledge(documentos)
    return AskAssistantUseCase(assistant, knowledge), assistant, knowledge


# ADR-0013 (#251): un trabajador sin rol de gestor llega como worker al puerto y a la fuente
async def test_trabajador_llega_como_worker():
    caso, assistant, knowledge = _caso_de_uso()

    await caso.execute(
        is_platform_admin=False, membership_role="worker", question="como registro un turno", history=[]
    )

    assert assistant.llamadas[0]["role"] == AssistantRole.WORKER
    assert knowledge.llamadas[0][1] == AssistantRole.WORKER


# ADR-0013 (#251): un gestor llega como manager
async def test_gestor_llega_como_manager():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role="manager", question="ver jornadas", history=[])

    assert assistant.llamadas[0]["role"] == AssistantRole.MANAGER


# ADR-0013 (#251) y R-ACC-03: el administrador de plataforma llega como platform_admin
async def test_administrador_de_plataforma_llega_como_platform_admin():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=True, membership_role=None, question="alta de empresa", history=[])

    assert assistant.llamadas[0]["role"] == AssistantRole.PLATFORM_ADMIN


# ADR-0013 (#251): el PA con membresia de trabajador no baja a worker
async def test_administrador_con_membresia_de_trabajador_sigue_platform_admin():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=True, membership_role="worker", question="pregunta", history=[])

    assert assistant.llamadas[0]["role"] == AssistantRole.PLATFORM_ADMIN


# ADR-0013 (#251): sin membresia activa el caso de uso aplica worker (menor privilegio)
async def test_sin_membresia_activa_aplica_worker():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role=None, question="pregunta", history=[])

    assert assistant.llamadas[0]["role"] == AssistantRole.WORKER


# Spec #251 (aplicacion): la pregunta llega sin espacios sobrantes
async def test_pregunta_llega_sin_espacios_sobrantes():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role="worker", question="  hola  ", history=[])

    assert assistant.llamadas[0]["question"] == "hola"


# Spec #251 (aplicacion): el historial y los documentos se pasan sin cambios al puerto
async def test_historial_y_documentos_llegan_al_puerto():
    historial = [ConversationTurn(role="user", content="primero"), ConversationTurn(role="assistant", content="ok")]
    caso, assistant, knowledge = _caso_de_uso(documentos=["Doc A", "Doc B"])

    await caso.execute(is_platform_admin=False, membership_role="worker", question="siguiente", history=historial)

    llamada = assistant.llamadas[0]
    assert llamada["history"] == historial
    assert llamada["context_docs"] == ["Doc A", "Doc B"]
    assert knowledge.llamadas[0][0] == "siguiente"


# Spec #251 (aplicacion): la respuesta del puerto se devuelve tal cual
async def test_devuelve_la_respuesta_del_puerto():
    respuesta = "Podrias ir a Turnos y pulsar Nuevo"
    caso, _, _ = _caso_de_uso(respuesta=respuesta)

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado == respuesta


# Spec #251 (aplicacion): un fallo del proveedor se propaga sin tragarlo
async def test_fallo_del_proveedor_se_propaga():
    caso = AskAssistantUseCase(FakeAssistantUnavailable(), FakeKnowledge())

    with pytest.raises(AssistantUnavailableException):
        await caso.execute(is_platform_admin=False, membership_role="worker", question="pregunta", history=[])


# ADR-0013 (#251): la firma solo admite el rol de BD, la pregunta y el historial (sin ids ni datos de empresa)
def test_firma_de_execute_no_recibe_ids_ni_datos_de_empresa():
    parametros = inspect.signature(AskAssistantUseCase.execute).parameters

    assert set(parametros) == {"self", "is_platform_admin", "membership_role", "question", "history"}
    assert all(p.kind == inspect.Parameter.KEYWORD_ONLY for name, p in parametros.items() if name != "self")


# ADR-0013 (#251): al puerto solo llegan pregunta, rol, historial y documentos, sin identificadores
async def test_llamada_al_puerto_no_lleva_identificadores():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role="worker", question="pregunta", history=[])

    llamada = assistant.llamadas[0]
    assert set(llamada) == {"question", "role", "history", "context_docs"}
    assert isinstance(llamada["role"], AssistantRole)
    assert all(isinstance(doc, str) for doc in llamada["context_docs"])
