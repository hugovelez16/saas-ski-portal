"""Evaluacion de la recuperacion del asistente sobre la documentacion real (#618).

Cada caso pasa por `AskAssistantUseCase` (para que el historial cuente como en produccion) con la fuente
real sobre `docs/`, y exige la frase clave en los 4 primeros fragmentos. Las comparaciones ignoran
tildes y mayusculas. El proveedor es un doble: no se llama al modelo.
"""

import unicodedata
from pathlib import Path

import pytest
from src.assistant.application.ask_assistant import AskAssistantUseCase
from src.assistant.domain.assistant import AssistantPort, ConversationTurn
from src.assistant.infrastructure import markdown_knowledge
from src.assistant.infrastructure.markdown_knowledge import ARCHIVOS_RAIZ, MarkdownKnowledgeSource

DOCS_REALES = Path(__file__).resolve().parents[3] / "docs"
TOP = 4
W, M, PA = "worker", "manager", "platform_admin"
# #619 (puntos 2 a 4): marcas que no deben llegar al asistente: ids de regla, codigos HTTP, endpoints,
# atributos tecnicos y secciones de plantilla de la documentacion
PROHIBIDOS_EN_CONTEXTO = (
    "R-",
    "409",
    "per_unit",
    "/api/",
    "/v2/",
    "GET /",
    "POST /",
    "Plantilla de fichero",
    "Formato de las reglas",
)

INVITACION = ("Como invito a un trabajador?",)

# (rol, preguntas previas del usuario, pregunta, frase clave)
CASOS = [
    (W, (), "como creo un turno desde el movil", 'en movil con el boton "+"'),
    (W, (), "donde veo lo que gano por cada turno", "lista de todos los turnos propios"),
    (W, (), "como sincronizo mis turnos con el calendario del movil", "enlace iCal privado"),
    (W, (), "como cambio mi contrasena", "Cambiar contrasena"),
    (W, (), "como activo la verificacion en dos pasos", "activar la verificacion en dos pasos"),
    (W, (), "como descargo un informe de mis turnos en pdf", "se descarga en PDF o CSV"),
    (W, (), "mi tarifa es neta o bruta", "bruta o neta"),
    (W, (), "puedo editar un turno en una empresa gestionada", "El trabajador no crea ni edita turnos"),
    (W, (), "como creo una empresa propia", "Nueva empresa"),
    (W, (), "cuantas empresas propias puedo tener", "maximo 5 empresas propias activas"),
    (W, (), "donde consulto el parte diario", "quien trabaja cuando"),
    (W, (), "puedo tener dos turnos que se solapan", "se solapan estan permitidos"),
    (W, ("Donde veo mis turnos?",), "y como los exporto?", "Exportar CSV"),
    (M, (), "como desactivo a un trabajador", "desactivar trabajadores"),
    (M, (), "como invito a un trabajador", "invitaciones por correo"),
    (M, (), "cuanto tarda en caducar una invitacion", "caduca en 7 dias"),
    (M, INVITACION, "Y cuanto tiempo vale?", "caduca en 7 dias"),
    (M, INVITACION, "puedo reenviarla o cancelarla?", "reenviarlas o cancelarlas"),
    (M, (), "como anado un turno a un miembro del equipo", "Anadir Registro"),
    (M, (), "donde cambio los tipos de turno", "cambiar los tipos de turno de la empresa"),
    (M, (), "que es un plus", "Un plus es una opcion"),
    (M, (), "la tarifa de un trabajador es neta o bruta", "unico ajuste bruto o neto"),
    (M, (), "donde exporto la facturacion del mes", "Tabla de facturacion por mes"),
    (M, (), "como envio un aviso a todo el equipo", "Envia un aviso de texto"),
    (M, (), "puedo borrar la empresa", 'se usa solo "suspender"'),
    (M, (), "cuanto cuesta el plan pista azul", "249"),
    (M, (), "cuanto dura la prueba gratuita", "Prueba gratuita de 14 dias"),
    (M, (), "puedo reactivar a un trabajador desactivado", "lo reactivan el manager"),
    (M, ("Como desactivo a un trabajador?",), "y se pierden sus turnos?", "conserva sus turnos"),
    (PA, (), "como suspendo una empresa", "Sirve para suspender una empresa"),
    (PA, (), "como borro una empresa", 'se usa solo "suspender"'),
    (PA, (), "donde veo el registro de auditoria", "/admin/audit-logs"),
    (PA, (), "como suplanto a un usuario", "Solo el PA suplanta"),
    (PA, (), "donde gestiono los modulos de una empresa", "Modulos y suscripciones por empresa"),
    (PA, (), "como paso una empresa de gestionada a autonoma", "Solo el PA cambia `is_managed`"),
    (M, (), "como creo un turno", "se anaden desde el dashboard o el calendario"),
    (M, (), "como creo un turno en la app", "se anaden desde el dashboard o el calendario"),
    (M, (), "he olvidado la contrasena", "Al restablecer la contrasena por correo"),
    (M, (), "como exporto a excel", "Exportar CSV"),
    (M, (), "necesito invitar a alguien", "Invitaciones por correo"),
]

# (rol, pregunta) que aun no traen su frase clave: pendientes de #619 y #620. El resto debe acertar.
# Si un pendiente empieza a acertar, el test falla (xfail estricto) y hay que sacarlo de esta lista.
PENDIENTES = {
    (M, "la tarifa de un trabajador es neta o bruta"),
    (M, "puedo borrar la empresa"),
    (M, "y se pierden sus turnos?"),
    (PA, "como borro una empresa"),
    (PA, "como suplanto a un usuario"),
    (PA, "como paso una empresa de gestionada a autonoma"),
}

# (rol, pregunta) sin documentacion que la responda
PREGUNTAS_SIN_DOCUMENTO = [
    (W, "que tiempo hara"),
    (W, "como saco la nomina"),
    (W, "modo oscuro"),
    (M, "que tiempo hara"),
    (M, "como saco la nomina"),
    (PA, "modo oscuro"),
]
# "tiempo" esta en un solo fragmento y pesa la mitad de la pregunta: se tolera ese fragmento.
MAXIMO_SIN_DOCUMENTO = {"que tiempo hara": 1}


def _casos_parametrizados():
    for rol, previas, pregunta, frase in CASOS:
        marcas = []
        if (rol, pregunta) in PENDIENTES:
            marcas.append(pytest.mark.xfail(strict=True, reason="pendiente de #619 y #620"))
        yield pytest.param(rol, previas, pregunta, frase, marks=marcas, id=f"{rol}-{pregunta}")


class _AsistenteEspia(AssistantPort):
    """Doble del proveedor: guarda los documentos recibidos."""

    def __init__(self):
        self.context_docs: list[str] = []

    async def ask(self, question, role, history, context_docs, company_mode=None, device=None):
        self.context_docs = context_docs
        return "ok"


@pytest.fixture(scope="module")
def fuente():
    return MarkdownKnowledgeSource(DOCS_REALES)


def _normalizar(texto: str) -> str:
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


async def _recuperar(fuente, rol: str, previas: tuple[str, ...], pregunta: str) -> list[str]:
    asistente = _AsistenteEspia()
    historial = []
    for previa in previas:
        historial.append(ConversationTurn(role="user", content=previa))
        historial.append(ConversationTurn(role="assistant", content="De acuerdo."))
    await AskAssistantUseCase(asistente, fuente).execute(
        is_platform_admin=rol == PA,
        membership_role=None if rol == PA else rol,
        question=pregunta,
        history=historial,
    )
    return asistente.context_docs


# #618 (criterio 4): la tabla tiene tamano suficiente, cubre los tres roles y usa frases reales de docs/
def test_tabla_de_evaluacion_es_valida():
    rutas = [DOCS_REALES / nombre for nombre in (*markdown_knowledge.ARCHIVOS_DOMINIO, *ARCHIVOS_RAIZ)]
    documentacion = _normalizar("\n".join(ruta.read_text(encoding="utf-8") for ruta in rutas))

    assert len(CASOS) >= 30
    assert {rol for rol, *_ in CASOS} == {W, M, PA}
    ausentes = [frase for *_, frase in CASOS if _normalizar(frase) not in documentacion]
    assert not ausentes, f"frases clave que no estan en docs/: {ausentes}"
    assert PENDIENTES <= {(rol, pregunta) for rol, _, pregunta, _ in CASOS}


# #618 (criterios 1, 2 y 4): cada caso no pendiente trae su frase clave en el top 4
@pytest.mark.parametrize(("rol", "previas", "pregunta", "frase"), _casos_parametrizados())
async def test_recuperacion_trae_la_frase_clave(fuente, rol, previas, pregunta, frase):
    docs = (await _recuperar(fuente, rol, previas, pregunta))[:TOP]

    assert any(_normalizar(frase) in _normalizar(doc) for doc in docs), [doc[:60] for doc in docs]


# #618 (criterio 2): una pregunta sin documento no recibe fragmentos (salvo la tolerancia anotada)
@pytest.mark.parametrize(("rol", "pregunta"), PREGUNTAS_SIN_DOCUMENTO)
async def test_pregunta_sin_documento_no_recibe_fragmentos(fuente, rol, pregunta):
    docs = await _recuperar(fuente, rol, (), pregunta)

    assert len(docs) <= MAXIMO_SIN_DOCUMENTO.get(pregunta, 0), f"inesperados: {[doc[:60] for doc in docs]}"


def _todas_las_preguntas():
    for rol, previas, pregunta, _ in CASOS:
        yield pytest.param(rol, previas, pregunta, id=f"caso-{rol}-{pregunta}")
    for rol, pregunta in PREGUNTAS_SIN_DOCUMENTO:
        yield pytest.param(rol, (), pregunta, id=f"sin-documento-{rol}-{pregunta}")


# #619 (puntos 2 a 4): ningun documento enviado al asistente lleva ids de regla, codigos HTTP, endpoints,
# atributos tecnicos ni secciones de plantilla, para ninguna pregunta de la evaluacion
@pytest.mark.parametrize(("rol", "previas", "pregunta"), _todas_las_preguntas())
async def test_contexto_no_lleva_marcas_internas(fuente, rol, previas, pregunta):
    docs = await _recuperar(fuente, rol, previas, pregunta)

    for doc in docs:
        encontradas = [marca for marca in PROHIBIDOS_EN_CONTEXTO if marca in doc]
        assert not encontradas, f"{encontradas} en: {doc[:120]}"


# #619 (puntos 2, 3 y 4): la frase clave de cada pregunta de contenido aparece en el contexto que recibe el asistente
CONTENIDO_EN_CONTEXTO = [
    (W, "mi tarifa es neta o bruta", "is_gross"),
    (M, "que es un plus por unidad", "por unidad"),
    (PA, "que es el contexto neutro", "contexto neutro"),
    (M, "puedo borrar la empresa", "no se borra"),
]


@pytest.mark.parametrize(
    ("rol", "pregunta", "clave"),
    CONTENIDO_EN_CONTEXTO,
    ids=[f"{rol}-{pregunta}" for rol, pregunta, _ in CONTENIDO_EN_CONTEXTO],
)
async def test_contexto_incluye_la_frase_clave_de_la_pregunta(fuente, rol, pregunta, clave):
    docs = await _recuperar(fuente, rol, (), pregunta)

    assert any(_normalizar(clave) in _normalizar(doc) for doc in docs), [doc[:60] for doc in docs]
