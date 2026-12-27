"""Preguntas frecuentes como fuente de conocimiento del asistente de ayuda (#620).

El fichero `docs/producto/preguntas-frecuentes.md` debe estar en la lista cerrada `ARCHIVOS_RAIZ`, sus
secciones ### deben ser recuperables por `find_relevant` y cada una debe caber en 800 caracteres. Las
secciones ## "Gestor (manager)" y "Administrador de plataforma" heredan la restriccion por rol del mapa
de pantallas (#621). Solo este fichero lee `docs/` reales; el resto se monta en tmp_path.
"""

import re
from pathlib import Path

import pytest
from src.assistant.domain.assistant import AssistantRole
from src.assistant.infrastructure.markdown_knowledge import ARCHIVOS_RAIZ, MarkdownKnowledgeSource

RAIZ_REPO = Path(__file__).resolve().parents[3]
DOCS_REALES = RAIZ_REPO / "docs"
FAQ_REAL = DOCS_REALES / "producto" / "preguntas-frecuentes.md"
RUTA_FAQ = "producto/preguntas-frecuentes.md"
LIMITE_FRAGMENTO = 800
TOP = 3

RE_TITULO_H3 = re.compile(r"^###\s+(.*\S)\s*$", re.MULTILINE)
RE_TITULO_H2 = re.compile(r"^##\s+(.*\S)\s*$", re.MULTILINE)

TITULO_CREAR_TURNO = "Crear un turno (registrar una jornada"
TITULO_APUNTAR_MONITOR = "Apuntar un turno a un monitor"
TITULO_DESACTIVAR = "Activar o desactivar a un trabajador"
TITULO_SINCRONIZAR = "Sincronizar mis turnos"
TITULO_SUSPENDER = "Suspender una empresa"


def _titulos_h3() -> list[str]:
    return [m.group(1).strip() for m in RE_TITULO_H3.finditer(FAQ_REAL.read_text(encoding="utf-8"))]


def _secciones_h2_restringidas() -> list[str]:
    """Titulos ## del FAQ que solo ven gestor o administrador (no el trabajador)."""
    h2 = [m.group(1).strip() for m in RE_TITULO_H2.finditer(FAQ_REAL.read_text(encoding="utf-8"))]
    return [titulo for titulo in h2 if titulo in ("Gestor (manager)", "Administrador de plataforma")]


def _escribir(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


def _faq_en(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    _escribir(docs / RUTA_FAQ, FAQ_REAL.read_text(encoding="utf-8"))
    return docs


# #620 (faq): la FAQ figura en la lista cerrada de ficheros raiz del asistente
def test_faq_esta_en_la_lista_cerrada():
    assert RUTA_FAQ in ARCHIVOS_RAIZ


# #620 (faq): casos de recuperacion sin modelo; el fragmento esperado aparece entre los TOP primeros
CASOS_RECUPERACION = [
    (AssistantRole.WORKER, "Como registro una jornada?", [TITULO_CREAR_TURNO]),
    (AssistantRole.WORKER, "Como creo un turno?", [TITULO_CREAR_TURNO]),
    (AssistantRole.MANAGER, "Como registro una jornada?", [TITULO_APUNTAR_MONITOR, TITULO_CREAR_TURNO]),
    (AssistantRole.MANAGER, "Como creo un turno?", [TITULO_APUNTAR_MONITOR, TITULO_CREAR_TURNO]),
    (AssistantRole.MANAGER, "Como desactivo a un trabajador?", [TITULO_DESACTIVAR]),
    (AssistantRole.WORKER, "Como sincronizo mis turnos con Google Calendar?", [TITULO_SINCRONIZAR]),
    (AssistantRole.MANAGER, "Como apunto una clase?", [TITULO_APUNTAR_MONITOR, TITULO_CREAR_TURNO]),
    (AssistantRole.WORKER, "Como apunto una clase?", [TITULO_CREAR_TURNO]),
]


@pytest.mark.parametrize(
    ("rol", "pregunta", "prefijos"),
    CASOS_RECUPERACION,
    ids=[f"{rol.value}: {pregunta}" for rol, pregunta, _ in CASOS_RECUPERACION],
)
def test_pregunta_recupera_la_seccion_de_faq_esperada(rol, pregunta, prefijos):
    # #620 (faq): alguno de los prefijos esperados aparece entre los TOP primeros fragmentos
    resultados = MarkdownKnowledgeSource(DOCS_REALES).find_relevant(pregunta, rol)

    top = resultados[:TOP]
    encontrado = any(texto.startswith(prefijo) for texto in top for prefijo in prefijos)
    resumen = [texto[:60] for texto in resultados]
    assert encontrado, (
        f"pregunta: {pregunta!r}; esperado uno de {prefijos} en los {TOP} primeros; "
        f"resultados (60 caracteres): {resumen}"
    )


# #620 (faq): cada seccion ### se carga como fragmento propio y ninguna supera 800 caracteres
def test_cada_seccion_h3_se_carga_y_cabe_en_800_caracteres():
    titulos = _titulos_h3()
    # Control: el fichero tiene secciones ###; sin esto el test pasaria vacio
    assert titulos

    fragmentos = [f.texto for f in MarkdownKnowledgeSource(DOCS_REALES)._cargar()]

    sin_fragmento = [t for t in titulos if not any(f.startswith(t + ": ") for f in fragmentos)]
    assert not sin_fragmento, f"secciones ### sin fragmento cargado: {sin_fragmento}"

    demasiado_largas = [
        (len(f), f[:60])
        for f in fragmentos
        if any(f.startswith(t + ": ") for t in titulos) and len(f) > LIMITE_FRAGMENTO
    ]
    assert not demasiado_largas, f"secciones de mas de {LIMITE_FRAGMENTO} caracteres: {demasiado_largas}"


# #620 (faq): restriccion por rol. Con solo la FAQ, un trabajador no recibe las secciones de gestor ni de
# administrador; un gestor no recibe las de administrador (#621).
PREGUNTAS_GESTOR_O_ADMIN_PARA_TRABAJADOR = [
    "Como desactivo a un trabajador?",
    "Como apunto un turno del equipo a un monitor?",
    "Como cambio el precio de un monitor?",
    "Como creo un tipo de turno o un plus?",
    "Como exporto la facturacion de la empresa?",
    "Como suspendo una empresa?",
]


@pytest.mark.parametrize("pregunta", PREGUNTAS_GESTOR_O_ADMIN_PARA_TRABAJADOR, ids=PREGUNTAS_GESTOR_O_ADMIN_PARA_TRABAJADOR)
def test_trabajador_no_recibe_secciones_de_gestor_ni_de_administrador(tmp_path, pregunta):
    # #620 (faq): el worker no recibe fragmentos de las secciones ## restringidas ni rutas de gestor o admin
    fuente = MarkdownKnowledgeSource(_faq_en(tmp_path))
    restringidos = tuple(_titulos_h3_restringidos())
    # Control: la FAQ carga la seccion de gestor; sin esto la exclusion pasaria en vacio
    assert any(f.texto.startswith(TITULO_DESACTIVAR) for f in fuente._cargar())

    resultados = fuente.find_relevant(pregunta, AssistantRole.WORKER)

    for texto in resultados:
        assert "/manager/" not in texto, texto[:120]
        assert "/admin/" not in texto, texto[:120]
        assert not texto.startswith(restringidos), texto[:120]


@pytest.mark.parametrize("pregunta", PREGUNTAS_GESTOR_O_ADMIN_PARA_TRABAJADOR, ids=PREGUNTAS_GESTOR_O_ADMIN_PARA_TRABAJADOR)
def test_gestor_no_recibe_secciones_de_administrador(tmp_path, pregunta):
    # #620 (faq): el manager no recibe fragmentos de la seccion ## Administrador de plataforma
    fuente = MarkdownKnowledgeSource(_faq_en(tmp_path))
    de_admin = tuple(_titulos_h3_de_administrador())
    # Control: la FAQ carga la seccion de administrador; sin esto la exclusion pasaria en vacio
    assert any(f.texto.startswith(TITULO_SUSPENDER) for f in fuente._cargar())

    resultados = fuente.find_relevant(pregunta, AssistantRole.MANAGER)

    for texto in resultados:
        assert "/admin/" not in texto, texto[:120]
        assert not texto.startswith(de_admin), texto[:120]


# #620 (faq): control, el gestor si recibe su seccion y el administrador ve las de gestor y de administrador;
# sin esto las exclusiones anteriores podrian pasar en vacio.
def test_gestor_recibe_su_seccion_y_administrador_ve_todas(tmp_path):
    fuente = MarkdownKnowledgeSource(_faq_en(tmp_path))

    para_gestor = fuente.find_relevant("Como desactivo a un trabajador?", AssistantRole.MANAGER)
    assert any(t.startswith(TITULO_DESACTIVAR) for t in para_gestor), [t[:60] for t in para_gestor]

    para_admin = fuente.find_relevant("Como suspendo una empresa?", AssistantRole.PLATFORM_ADMIN)
    assert any(t.startswith(TITULO_SUSPENDER) for t in para_admin), [t[:60] for t in para_admin]

    para_admin_gestor = fuente.find_relevant("Como desactivo a un trabajador?", AssistantRole.PLATFORM_ADMIN)
    assert any(t.startswith(TITULO_DESACTIVAR) for t in para_admin_gestor), [t[:60] for t in para_admin_gestor]


def _titulos_h3_restringidos() -> list[str]:
    """Titulos ### que cuelgan de una seccion ## restringida (gestor o administrador)."""
    return _titulos_h3_bajo(("Gestor (manager)", "Administrador de plataforma"))


def _titulos_h3_de_administrador() -> list[str]:
    return _titulos_h3_bajo(("Administrador de plataforma",))


def _titulos_h3_bajo(h2_buscados: tuple[str, ...]) -> list[str]:
    """Recorre el FAQ real y devuelve los ### que aparecen bajo alguna de las ## indicadas."""
    bajo_h2: list[str] = []
    dentro = False
    for linea in FAQ_REAL.read_text(encoding="utf-8").splitlines():
        if linea.startswith("## "):
            dentro = linea[3:].strip() in h2_buscados
        elif linea.startswith("### ") and dentro:
            bajo_h2.append(linea[4:].strip())
    # Control: hay secciones que comprobar; sin esto el filtro de titulos pasaria en vacio
    assert bajo_h2, f"sin ### bajo {h2_buscados}"
    return bajo_h2
