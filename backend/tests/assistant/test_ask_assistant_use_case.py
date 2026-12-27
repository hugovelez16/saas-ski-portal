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

    async def ask(self, question, role, history, context_docs, company_mode=None, device=None):
        self.llamadas.append(
            {
                "question": question,
                "role": role,
                "history": history,
                "context_docs": context_docs,
                "company_mode": company_mode,
                "device": device,
            }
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

    async def ask(self, question, role, history, context_docs, company_mode=None, device=None):
        raise AssistantUnavailableException("El asistente no esta disponible en este momento")


def _caso_de_uso(respuesta="respuesta de prueba", documentos=None):
    # Por defecto hay documentacion: needs_human solo se activa en los tests que lo piden.
    documentos = ["Doc de prueba"] if documentos is None else documentos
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

    assert resultado.answer == respuesta


# Spec #251 (aplicacion): un fallo del proveedor se propaga sin tragarlo
async def test_fallo_del_proveedor_se_propaga():
    caso = AskAssistantUseCase(FakeAssistantUnavailable(), FakeKnowledge())

    with pytest.raises(AssistantUnavailableException):
        await caso.execute(is_platform_admin=False, membership_role="worker", question="pregunta", history=[])


# ADR-0013 (#251): la firma solo admite el rol de BD, la pregunta y el historial (sin ids ni datos de empresa)
def test_firma_de_execute_no_recibe_ids_ni_datos_de_empresa():
    parametros = inspect.signature(AskAssistantUseCase.execute).parameters

    # #621: el caso de uso admite is_managed (modo de empresa) y device, ademas de los anteriores
    assert set(parametros) == {
        "self",
        "is_platform_admin",
        "membership_role",
        "question",
        "history",
        "is_managed",
        "device",
    }
    assert all(p.kind == inspect.Parameter.KEYWORD_ONLY for name, p in parametros.items() if name != "self")


# ADR-0013 (#251): al puerto solo llegan pregunta, rol, historial y documentos, sin identificadores
async def test_llamada_al_puerto_no_lleva_identificadores():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role="worker", question="pregunta", history=[])

    llamada = assistant.llamadas[0]
    assert set(llamada) == {"question", "role", "history", "context_docs", "company_mode", "device"}
    assert isinstance(llamada["role"], AssistantRole)
    assert all(isinstance(doc, str) for doc in llamada["context_docs"])


# #621 (caso de uso): is_managed True llega al puerto como CompanyMode.MANAGED
async def test_is_managed_verdadero_llega_como_empresa_gestionada():
    from src.assistant.domain.assistant import CompanyMode

    caso, assistant, _ = _caso_de_uso()

    await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[], is_managed=True
    )

    assert assistant.llamadas[0]["company_mode"] == CompanyMode.MANAGED


# #621 (caso de uso): is_managed False llega como CompanyMode.AUTONOMOUS
async def test_is_managed_falso_llega_como_empresa_autonoma():
    from src.assistant.domain.assistant import CompanyMode

    caso, assistant, _ = _caso_de_uso()

    await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[], is_managed=False
    )

    assert assistant.llamadas[0]["company_mode"] == CompanyMode.AUTONOMOUS


# #621 (caso de uso): sin is_managed (PA sin empresa) el puerto recibe company_mode None
async def test_sin_is_managed_el_puerto_recibe_company_mode_none():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=True, membership_role=None, question="pregunta", history=[])

    assert assistant.llamadas[0]["company_mode"] is None


# #621 (caso de uso): device MOBILE llega al puerto como Device.MOBILE
async def test_device_movil_llega_al_puerto():
    from src.assistant.domain.assistant import Device

    caso, assistant, _ = _caso_de_uso()

    await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[], device=Device.MOBILE
    )

    assert assistant.llamadas[0]["device"] == Device.MOBILE


# #621 (caso de uso): device DESKTOP llega al puerto como Device.DESKTOP
async def test_device_escritorio_llega_al_puerto():
    from src.assistant.domain.assistant import Device

    caso, assistant, _ = _caso_de_uso()

    await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[], device=Device.DESKTOP
    )

    assert assistant.llamadas[0]["device"] == Device.DESKTOP


# #621 (caso de uso): sin device el puerto recibe None
async def test_sin_device_el_puerto_recibe_none():
    caso, assistant, _ = _caso_de_uso()

    await caso.execute(is_platform_admin=False, membership_role="worker", question="pregunta", history=[])

    assert assistant.llamadas[0]["device"] is None


# #621 (caso de uso): la respuesta devuelta es un AssistantReply
async def test_devuelve_un_assistant_reply():
    from src.assistant.domain.assistant import AssistantReply

    caso, _, _ = _caso_de_uso()

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert isinstance(resultado, AssistantReply)


# #621 (caso de uso): con documentacion y sin marca, needs_human es False y la respuesta no cambia
async def test_sin_marca_y_con_documentacion_no_necesita_persona():
    caso, _, _ = _caso_de_uso(respuesta="Podrias ir a Turnos y pulsar Nuevo", documentos=["Doc"])

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado.needs_human is False
    assert resultado.answer == "Podrias ir a Turnos y pulsar Nuevo"


# #621 (caso de uso): la marca de persona se quita de la respuesta y activa needs_human
async def test_marca_de_persona_activa_needs_human_y_se_quita():
    from src.assistant.domain.prompt import PERSON_MARK

    caso, _, _ = _caso_de_uso(respuesta=f"Esto no lo se {PERSON_MARK}", documentos=["Doc"])

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado.needs_human is True
    assert PERSON_MARK not in resultado.answer
    assert resultado.answer == "Esto no lo se"


# #621 (caso de uso): se quitan todas las apariciones de la marca y el texto se recorta
async def test_todas_las_apariciones_de_la_marca_se_quitan():
    from src.assistant.domain.prompt import PERSON_MARK

    caso, _, _ = _caso_de_uso(
        respuesta=f"{PERSON_MARK} Podrias ir a Turnos. {PERSON_MARK}", documentos=["Doc"]
    )

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado.needs_human is True
    assert PERSON_MARK not in resultado.answer
    assert resultado.answer == "Podrias ir a Turnos."


# #621 (caso de uso): si tras quitar la marca no queda texto, se devuelve la frase de derivacion
@pytest.mark.parametrize("respuesta", ["[[PERSONA]]", "  [[PERSONA]]  ", "[[PERSONA]] [[PERSONA]]"])
async def test_solo_marca_devuelve_la_frase_de_derivacion(respuesta):
    caso, _, _ = _caso_de_uso(respuesta=respuesta, documentos=["Doc"])

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado.needs_human is True
    assert resultado.answer == "Esto es algo más específico y prefiero que te lo resuelva una persona."


# #621 (caso de uso): una fuente sin fragmentos activa needs_human aunque la respuesta no tenga marca
async def test_lista_vacia_de_fuente_activa_needs_human_sin_tocar_la_respuesta():
    caso, _, _ = _caso_de_uso(respuesta="Podrias ir a Turnos", documentos=[])

    resultado = await caso.execute(
        is_platform_admin=False, membership_role="worker", question="pregunta", history=[]
    )

    assert resultado.needs_human is True
    assert resultado.answer == "Podrias ir a Turnos"
