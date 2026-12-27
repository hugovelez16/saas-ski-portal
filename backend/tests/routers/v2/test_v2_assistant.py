"""Endpoint POST /v2/assistant/ask (#251): rol derivado de BD, validacion y proveedor no configurado.

Reglas: ADR-0013 (rol desde BD, R-ACC-02 y R-ACC-03, el cuerpo no fija el rol) y el limite de
longitud de la pregunta y del historial (schemas en routers/v2/assistant_schemas.py).
El asistente real se sustituye con dependency_overrides; el 503 se prueba sin sustitucion.
#621: el endpoint deduce el modo de empresa (gestionada o autonoma) de la empresa activa de la sesion.
Por eso aplica el aislamiento entre empresas: el modo sale solo de la empresa activa de la sesion; con un
token de una empresa en la que el usuario no es miembro activo se responde 200 sin modo (None).
"""

import main
import pytest
from routers.v2 import deps as v2_deps
from src.assistant.domain.assistant import (
    AssistantPort,
    AssistantRole,
    AssistantTimeoutException,
    AssistantUnavailableException,
    ConversationTurn,
    KnowledgeSourcePort,
)

from tests.factories import as_user, make_company, make_member, make_user

URL = "/v2/assistant/ask"
MENSAJE_NO_CONFIGURADO = "El asistente de ayuda no esta configurado"
MENSAJE_NO_DISPONIBLE = "El asistente no esta disponible en este momento"


class FakeAssistant(AssistantPort):
    """Doble del puerto: registra cada llamada y responde con un texto fijo o lanza el error indicado."""

    def __init__(self, respuesta: str = "respuesta de prueba"):
        self.respuesta = respuesta
        self.error: Exception | None = None
        self.llamadas: list[dict] = []

    async def ask(self, question, role, history, context_docs, company_mode=None, device=None):
        self.llamadas.append(
            {
                "question": question,
                "role": role,
                "history": history,
                "company_mode": company_mode,
                "device": device,
            }
        )
        if self.error is not None:
            raise self.error
        return self.respuesta


class FakeKnowledge(KnowledgeSourcePort):
    """Doble de la fuente de documentacion: devuelve siempre los fragmentos indicados."""

    def __init__(self, documentos: list[str]):
        self.documentos = documentos

    def find_relevant(self, question, role, previous_questions=()):
        return self.documentos


@pytest.fixture
def conocimiento_falso():
    fake = FakeKnowledge(["Documento de prueba"])
    main.app.dependency_overrides[v2_deps.get_knowledge_source] = lambda: fake
    yield fake
    main.app.dependency_overrides.pop(v2_deps.get_knowledge_source, None)


@pytest.fixture
def asistente_falso(conocimiento_falso):
    fake = FakeAssistant()
    main.app.dependency_overrides[v2_deps.get_assistant] = lambda: fake
    yield fake
    main.app.dependency_overrides.pop(v2_deps.get_assistant, None)


def _trabajador(db, client, **claims):
    empresa = make_company(db)
    usuario = make_user(db)
    make_member(db, usuario, empresa, role="worker")
    return as_user(client, usuario, empresa, claims=claims or None)


def _pregunta(texto: str = "como registro un turno", **extra) -> dict:
    return {"question": texto, **extra}


# ADR-0013 (#251): un trabajador llega al asistente con el rol worker y recibe la respuesta
def test_trabajador_recibe_respuesta_con_rol_worker(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"answer": "respuesta de prueba", "needs_human": False}
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.WORKER


# ADR-0013 (#251): un gestor de empresa llega con el rol manager
def test_gestor_llega_con_rol_manager(client, db, asistente_falso):
    empresa = make_company(db)
    gestor = make_user(db)
    make_member(db, gestor, empresa, role="manager")
    as_user(client, gestor, empresa)

    resp = client.post(URL, json=_pregunta("ver jornadas del equipo"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.MANAGER


# ADR-0013 (#251) y R-ACC-03: el administrador de plataforma llega con platform_admin (sin empresa)
def test_administrador_de_plataforma_llega_con_rol_platform_admin(client, db, asistente_falso):
    pa = make_user(db, role="admin")
    as_user(client, pa)

    resp = client.post(URL, json=_pregunta("como doy de alta una empresa"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.PLATFORM_ADMIN


# ADR-0013 (#251): el administrador de plataforma con membresia de trabajador sigue como platform_admin
def test_administrador_con_membresia_de_trabajador_sigue_platform_admin(client, db, asistente_falso):
    empresa = make_company(db)
    pa = make_user(db, role="admin")
    make_member(db, pa, empresa, role="worker")
    as_user(client, pa, empresa)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.PLATFORM_ADMIN


# R-ACC-03 (ADR-0013 #251): los claims is_admin y role del token se ignoran; el rol sale de BD
def test_claims_del_token_no_elevan_el_rol(client, db, asistente_falso):
    _trabajador(db, client, is_admin=True, role="admin")

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.WORKER


# ADR-0013 (#251): un rol o una marca de plataforma en el cuerpo no tienen efecto
def test_rol_en_el_cuerpo_no_tiene_efecto(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(
        URL,
        json=_pregunta(role="platform_admin", is_platform_admin=True, is_admin=True),
    )

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.WORKER


# Spec #251 (endpoint): el historial llega al puerto como turnos en el mismo orden
def test_historial_llega_como_turnos_en_orden(client, db, asistente_falso):
    _trabajador(db, client)
    historial = [
        {"role": "user", "content": "hola"},
        {"role": "assistant", "content": "buenas"},
    ]

    resp = client.post(URL, json=_pregunta("y luego", history=historial))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["history"] == [
        ConversationTurn(role="user", content="hola"),
        ConversationTurn(role="assistant", content="buenas"),
    ]


# R-ACC-02 (ADR-0013 #251): sin sesion no se llama al asistente y se responde 401
def test_sin_sesion_responde_401(client, asistente_falso):
    client.cookies.clear()

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 401, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): sin proveedor configurado el endpoint responde 503 con el mensaje del dominio
def test_sin_proveedor_configurado_responde_503(client, db, monkeypatch):
    monkeypatch.delenv("ASSISTANT_PROVIDER", raising=False)
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 503, resp.text
    assert resp.json()["detail"] == MENSAJE_NO_CONFIGURADO


# Spec #629 (endpoint): si el CLI agota su tiempo el endpoint responde 504 con el mensaje del dominio
def test_timeout_del_asistente_responde_504(client, db, asistente_falso):
    asistente_falso.error = AssistantTimeoutException(MENSAJE_NO_DISPONIBLE)
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 504, resp.text
    assert resp.json()["detail"] == MENSAJE_NO_DISPONIBLE


# Spec #629 (endpoint): cualquier otro fallo del asistente sigue en 503 con el mensaje del dominio
def test_no_disponible_del_asistente_responde_503(client, db, asistente_falso):
    asistente_falso.error = AssistantUnavailableException(MENSAJE_NO_DISPONIBLE)
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 503, resp.text
    assert resp.json()["detail"] == MENSAJE_NO_DISPONIBLE


# Spec #251 (endpoint): una pregunta vacia o solo con espacios responde 422 sin llamar al asistente
@pytest.mark.parametrize("texto", ["", "   "])
def test_pregunta_vacia_responde_422(client, db, asistente_falso, texto):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(texto))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): una pregunta de 2000 caracteres es el limite valido
def test_pregunta_de_2000_caracteres_es_valida(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta("a" * 2000))

    assert resp.status_code == 200, resp.text


# Spec #251 (endpoint): una pregunta de 2001 caracteres responde 422 sin llamar al asistente
def test_pregunta_de_2001_caracteres_responde_422(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta("a" * 2001))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): un historial de 10 turnos es el limite valido
def test_historial_de_10_turnos_es_valido(client, db, asistente_falso):
    _trabajador(db, client)
    historial = [{"role": "user", "content": f"turno {i}"} for i in range(10)]

    resp = client.post(URL, json=_pregunta(history=historial))

    assert resp.status_code == 200, resp.text


# Spec #251 (endpoint): un historial de 11 turnos responde 422 sin llamar al asistente
def test_historial_de_11_turnos_responde_422(client, db, asistente_falso):
    _trabajador(db, client)
    historial = [{"role": "user", "content": f"turno {i}"} for i in range(11)]

    resp = client.post(URL, json=_pregunta(history=historial))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): un turno vacio o de mas de 4000 caracteres responde 422
@pytest.mark.parametrize("contenido", ["", "a" * 4001])
def test_turno_con_contenido_fuera_de_limite_responde_422(client, db, asistente_falso, contenido):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(history=[{"role": "user", "content": contenido}]))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): solo se admiten los roles user y assistant en el historial
def test_turno_con_rol_no_permitido_responde_422(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(history=[{"role": "system", "content": "instrucciones"}]))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# Spec #251 (endpoint): la respuesta tiene exactamente la clave answer
def test_respuesta_solo_contiene_answer(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert set(resp.json()) == {"answer", "needs_human"}


# R-ACC-02 (ADR-0013 #251): sin sesion se responde 401 aunque el proveedor no este configurado (no 503)
def test_sin_sesion_y_sin_proveedor_responde_401(client, monkeypatch):
    monkeypatch.delenv("ASSISTANT_PROVIDER", raising=False)
    client.cookies.clear()

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 401, resp.text


# Politica de "ver como" (#251): un PA en "ver como" es de solo lectura; el asistente no se llama
def test_pa_en_ver_como_responde_403_y_no_llama_al_asistente(client, db, asistente_falso):
    empresa = make_company(db)
    pa = make_user(db, role="admin")
    as_user(client, pa, empresa, claims={"view_as": "manager"})

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 403, resp.text
    assert asistente_falso.llamadas == []


# Politica de suplantacion (#251): una sesion suplantada es de solo lectura; el asistente no se llama
def test_sesion_suplantada_responde_403_y_no_llama_al_asistente(client, db, asistente_falso):
    empresa = make_company(db)
    pa = make_user(db, role="admin")
    trabajador = make_user(db)
    make_member(db, trabajador, empresa, role="worker")
    as_user(client, trabajador, empresa, scope="impersonated", claims={"admin_user_id": str(pa.id)})

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 403, resp.text
    assert asistente_falso.llamadas == []


# #253 (R-ACC-90): por debajo del limite por minuto el asistente responde 200
def test_bajo_el_limite_responde_200(client, db, asistente_falso, monkeypatch):
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT_PER_MINUTE", "2")
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text


# #253 (R-ACC-90): la peticion que supera el limite responde 429 con Retry-After y no llama al asistente
def test_sobre_el_limite_responde_429_con_retry_after_y_no_llama_al_asistente(client, db, asistente_falso, monkeypatch):
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT_PER_MINUTE", "2")
    _trabajador(db, client)
    assert client.post(URL, json=_pregunta()).status_code == 200
    assert client.post(URL, json=_pregunta()).status_code == 200

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 429, resp.text
    assert int(resp.headers["Retry-After"]) > 0
    assert isinstance(resp.json()["detail"], str) and resp.json()["detail"]
    assert len(asistente_falso.llamadas) == 2


# #253 (R-ACC-90): dos usuarios distintos no comparten contador; el segundo sigue admitido
def test_usuarios_distintos_no_comparten_contador(client, db, asistente_falso, monkeypatch):
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT_PER_MINUTE", "1")
    _trabajador(db, client)
    assert client.post(URL, json=_pregunta()).status_code == 200
    assert client.post(URL, json=_pregunta()).status_code == 429

    _trabajador(db, client)
    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text


# #253 (R-ACC-91): Redis caido responde 503 y no llama al asistente
def test_redis_caido_responde_503_y_no_llama_al_asistente(client, db, asistente_falso, fake_redis):
    _trabajador(db, client)
    fake_redis.raise_errors = True

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 503, resp.text
    assert asistente_falso.llamadas == []


# #253 (R-ACC-90): el contador es por usuario autenticado, no por IP ni por cuerpo de la peticion
def test_contador_es_por_usuario_y_no_por_ip_ni_cuerpo(client, db, asistente_falso, monkeypatch):
    monkeypatch.setenv("ASSISTANT_RATE_LIMIT_PER_MINUTE", "2")
    _trabajador(db, client)
    assert client.post(URL, json=_pregunta("como registro un turno")).status_code == 200
    assert client.post(URL, json=_pregunta("como registro un turno")).status_code == 200

    resp = client.post(
        URL,
        json=_pregunta("otra pregunta distinta", history=[{"role": "user", "content": "hola"}]),
        headers={"X-Forwarded-For": "203.0.113.77"},
    )

    assert resp.status_code == 429, resp.text
    assert len(asistente_falso.llamadas) == 2


# ---------------------------------------------------------------------------
# #621 (respuestas claras): modo de empresa deducido de la sesion, dispositivo, marca de persona
# ---------------------------------------------------------------------------


# #621 (modo de empresa): un trabajador de empresa gestionada llega con CompanyMode.MANAGED
def test_trabajador_de_empresa_gestionada_llega_con_modo_managed(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode

    empresa = make_company(db, is_managed=True)
    trabajador = make_user(db)
    make_member(db, trabajador, empresa, role="worker")
    as_user(client, trabajador, empresa)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.WORKER
    assert asistente_falso.llamadas[0]["company_mode"] == CompanyMode.MANAGED


# #621 (modo de empresa): un trabajador de empresa autonoma llega con CompanyMode.AUTONOMOUS
def test_trabajador_de_empresa_autonoma_llega_con_modo_autonomous(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode

    empresa = make_company(db, is_managed=False)
    trabajador = make_user(db)
    make_member(db, trabajador, empresa, role="worker")
    as_user(client, trabajador, empresa)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["company_mode"] == CompanyMode.AUTONOMOUS


# #621 (modo de empresa): un gestor llega con rol MANAGER y el modo de su empresa activa
def test_gestor_de_empresa_gestionada_llega_con_rol_manager_y_modo_managed(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode

    empresa = make_company(db, is_managed=True)
    gestor = make_user(db)
    make_member(db, gestor, empresa, role="manager")
    as_user(client, gestor, empresa)

    resp = client.post(URL, json=_pregunta("donde invito a un trabajador"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["role"] == AssistantRole.MANAGER
    assert asistente_falso.llamadas[0]["company_mode"] == CompanyMode.MANAGED


# #621 (modo de empresa): el administrador de plataforma sin empresa activa llega sin modo
def test_administrador_sin_empresa_llega_con_modo_none(client, db, asistente_falso):
    pa = make_user(db, role="admin")
    as_user(client, pa)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["company_mode"] is None


# #621 (modo de empresa): is_managed y company_type del cuerpo se ignoran; manda la empresa de la sesion
def test_is_managed_y_company_type_del_cuerpo_se_ignoran(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode

    empresa = make_company(db, is_managed=False)
    trabajador = make_user(db)
    make_member(db, trabajador, empresa, role="worker")
    as_user(client, trabajador, empresa)

    resp = client.post(URL, json=_pregunta(is_managed=True, company_type="managed"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["company_mode"] == CompanyMode.AUTONOMOUS


# #621 (aislamiento): el modo sale de la empresa activa aunque el usuario sea miembro de otra gestionada
def test_modo_de_empresa_no_se_toma_de_otra_empresa_del_usuario(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode

    empresa_activa = make_company(db, is_managed=False)
    otra_gestionada = make_company(db, is_managed=True)
    trabajador = make_user(db)
    make_member(db, trabajador, empresa_activa, role="worker")
    make_member(db, trabajador, otra_gestionada, role="worker")
    as_user(client, trabajador, empresa_activa)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["company_mode"] == CompanyMode.AUTONOMOUS


# #621 (aislamiento): sin membresia en la empresa del token no se lee ni se envia su modo
def test_empresa_ajena_no_filtra_su_modo_al_asistente(client, db, asistente_falso):
    empresa_propia = make_company(db, is_managed=False)
    empresa_ajena = make_company(db, is_managed=True)
    trabajador = make_user(db)
    make_member(db, trabajador, empresa_propia, role="worker")
    as_user(client, trabajador, empresa_ajena)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["company_mode"] is None


# #621 (dispositivo): device "mobile" llega al puerto como Device.MOBILE
def test_device_movil_llega_al_puerto(client, db, asistente_falso):
    from src.assistant.domain.assistant import Device

    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(device="mobile"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["device"] == Device.MOBILE


# #621 (dispositivo): device "desktop" llega al puerto como Device.DESKTOP
def test_device_escritorio_llega_al_puerto(client, db, asistente_falso):
    from src.assistant.domain.assistant import Device

    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(device="desktop"))

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["device"] == Device.DESKTOP


# #621 (dispositivo): sin device el puerto recibe None
def test_sin_device_el_puerto_recibe_none(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert asistente_falso.llamadas[0]["device"] is None


# #621 (dispositivo): un valor de device fuera de mobile y desktop responde 422 y no llama al asistente
@pytest.mark.parametrize("valor", ["tablet", "MOBILE", "", "ordenador"])
def test_device_con_valor_no_permitido_responde_422(client, db, asistente_falso, valor):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta(device=valor))

    assert resp.status_code == 422, resp.text
    assert asistente_falso.llamadas == []


# #621 (respuesta): con documentacion y sin marca, needs_human es False
def test_needs_human_false_con_documentacion_y_sin_marca(client, db, asistente_falso):
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert resp.json()["needs_human"] is False


# #621 (respuesta): sin fragmentos de documentacion, needs_human es True
def test_needs_human_true_sin_documentacion(client, db, asistente_falso, conocimiento_falso):
    conocimiento_falso.documentos = []
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert resp.json()["needs_human"] is True


# #621 (respuesta): la marca de persona se quita de la respuesta JSON y activa needs_human
def test_marca_de_persona_se_quita_y_activa_needs_human(client, db, asistente_falso):
    from src.assistant.domain.prompt import PERSON_MARK

    asistente_falso.respuesta = f"Esto es mas especifico {PERSON_MARK}"
    _trabajador(db, client)

    resp = client.post(URL, json=_pregunta())

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"answer": "Esto es mas especifico", "needs_human": True}


# #621 (respuesta): los tres roles de la prueba producen prompts de sistema distintos
def test_tres_perfiles_producen_prompts_de_sistema_distintos(client, db, asistente_falso):
    from src.assistant.domain.assistant import CompanyMode
    from src.assistant.domain.prompt import build_system_prompt

    gestionada = make_company(db, is_managed=True)
    autonoma = make_company(db, is_managed=False)
    trabajador_gestionada = make_user(db)
    make_member(db, trabajador_gestionada, gestionada, role="worker")
    trabajador_autonoma = make_user(db)
    make_member(db, trabajador_autonoma, autonoma, role="worker")

    prompts = set()
    for usuario, empresa in [(trabajador_gestionada, gestionada), (trabajador_autonoma, autonoma)]:
        as_user(client, usuario, empresa)
        assert client.post(URL, json=_pregunta()).status_code == 200
    pa = make_user(db, role="admin")
    as_user(client, pa)
    assert client.post(URL, json=_pregunta()).status_code == 200

    for llamada in asistente_falso.llamadas:
        prompts.add(build_system_prompt(llamada["role"], llamada["company_mode"], llamada["device"]))

    modos = [llamada["company_mode"] for llamada in asistente_falso.llamadas]
    assert modos == [CompanyMode.MANAGED, CompanyMode.AUTONOMOUS, None]
    assert len(prompts) == 3
