"""Consulta de recuperacion con historial y limite de fragmentos del asistente (#618).

Se prueba el comportamiento con el caso de uso y la fuente reales, sin fijar como se combinan las
preguntas en el puerto. El proveedor es un doble: no se llama al modelo.
"""

from pathlib import Path

from src.assistant.application.ask_assistant import AskAssistantUseCase
from src.assistant.domain.assistant import AssistantPort, AssistantRole, ConversationTurn
from src.assistant.infrastructure.markdown_knowledge import MarkdownKnowledgeSource

DOCS_REALES = Path(__file__).resolve().parents[3] / "docs"
CADUCIDAD = "caduca en 7 dias"
SEGUIMIENTO = "Y cuanto tiempo vale?"


class _AsistenteEspia(AssistantPort):
    """Doble del proveedor: guarda los documentos recibidos."""

    def __init__(self):
        self.context_docs: list[str] = []

    async def ask(self, question, role, history, context_docs, company_mode=None, device=None):
        self.context_docs = context_docs
        return "ok"


def _usuario(texto: str) -> ConversationTurn:
    return ConversationTurn(role="user", content=texto)


def _asistente(texto: str) -> ConversationTurn:
    return ConversationTurn(role="assistant", content=texto)


async def _recuperar(pregunta: str, historial: list[ConversationTurn]) -> list[str]:
    asistente = _AsistenteEspia()
    caso = AskAssistantUseCase(asistente, MarkdownKnowledgeSource(DOCS_REALES))
    await caso.execute(is_platform_admin=False, membership_role="manager", question=pregunta, history=historial)
    return asistente.context_docs


# #618 (criterio 1) y R-MEM-07: la pregunta de seguimiento recupera la caducidad de la invitacion
async def test_seguimiento_recupera_la_caducidad_de_la_invitacion():
    historial = [_usuario("Como invito a un trabajador?"), _asistente("Podrias ir a Usuarios.")]

    docs = await _recuperar(SEGUIMIENTO, historial)

    assert any(CADUCIDAD in doc for doc in docs), [doc[:60] for doc in docs]


# #618 (criterio 1) y R-MEM-07: la penultima pregunta del usuario tambien entra en la consulta
async def test_penultima_pregunta_del_usuario_entra_en_la_consulta():
    historial = [
        _usuario("Como invito a un trabajador?"),
        _asistente("Podrias ir a Usuarios."),
        _usuario("Vale, y eso como?"),
        _asistente("Desde esa pantalla."),
    ]

    docs = await _recuperar(SEGUIMIENTO, historial)

    assert any(CADUCIDAD in doc for doc in docs), [doc[:60] for doc in docs]


# #618 (criterio 1): solo cuentan las dos ultimas preguntas; una tercera mas antigua no cambia nada
async def test_la_tercera_pregunta_mas_antigua_no_entra_en_la_consulta():
    recientes = [_usuario("Como invito a un trabajador?"), _usuario("Vale, y eso como?")]
    antigua = _usuario("Donde veo el registro de auditoria de las suplantaciones?")

    con_antigua = await _recuperar(SEGUIMIENTO, [antigua, *recientes])
    sin_antigua = await _recuperar(SEGUIMIENTO, recientes)

    assert con_antigua == sin_antigua


# #618 (criterio 1): las respuestas del asistente nunca entran en la consulta
async def test_las_respuestas_del_asistente_no_entran_en_la_consulta():
    respuesta = _asistente("Auditoria, suplantacion, facturacion y modulos de la plataforma")
    pregunta = "Como invito a un trabajador?"

    con_respuesta = await _recuperar(pregunta, [respuesta])
    sin_historial = await _recuperar(pregunta, [])

    assert con_respuesta == sin_historial


# #618 (criterio 2): por defecto se devuelven como maximo 4 fragmentos
def test_por_defecto_devuelve_como_maximo_cuatro_fragmentos(tmp_path):
    glosario = "".join(f"## Jornada {n}\n\nLa jornada numero {n}.\n\n" for n in range(8))
    (tmp_path / "glosario.md").write_text(glosario, encoding="utf-8")

    resultado = MarkdownKnowledgeSource(tmp_path).find_relevant("jornada", AssistantRole.WORKER)

    assert len(resultado) == 4
