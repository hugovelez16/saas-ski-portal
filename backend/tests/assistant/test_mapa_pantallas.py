"""Mapa de pantallas como fuente de conocimiento del asistente de ayuda (#328).

El fichero `docs/producto/mapa-de-pantallas.md` debe estar en la lista cerrada `ARCHIVOS_RAIZ` y sus
secciones deben ser recuperables por `find_relevant`. Las rutas citadas deben existir en el frontend y
cada seccion con ruta debe caber en 800 caracteres. Solo este fichero de tests lee `docs/` reales; el
resto de la suite monta sus documentos en tmp_path.
"""

import re
from pathlib import Path

import pytest
from src.assistant.domain.assistant import AssistantRole
from src.assistant.infrastructure.markdown_knowledge import ARCHIVOS_RAIZ, MarkdownKnowledgeSource

RAIZ_REPO = Path(__file__).resolve().parents[3]
DOCS_REALES = RAIZ_REPO / "docs"
MAPA_REAL = DOCS_REALES / "producto" / "mapa-de-pantallas.md"
APP_FRONTEND = RAIZ_REPO / "frontend" / "src" / "app" / "(app)"
RUTA_MAPA = "producto/mapa-de-pantallas.md"
LIMITE_FRAGMENTO = 800

# Rutas citadas: se ignora el sufijo de query y no se capturan rutas incrustadas en URLs.
RE_RUTA_MAPA = re.compile(
    r"(?<![\w/.])(/(?:admin|manager|list|calendar|dashboard|daily-report|reports|profile|help)"
    r"(?:/[\w\[\]-]+)*)"
)
RE_TITULO = re.compile(r"^#{2,3}\s+(.*\S)\s*$", re.MULTILINE)


def _titulos_del_mapa() -> list[str]:
    return [m.group(1).strip() for m in RE_TITULO.finditer(MAPA_REAL.read_text(encoding="utf-8"))]


def _escribir(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


# #328 (mapa): el mapa de pantallas figura en la lista cerrada de ficheros raiz del asistente
def test_mapa_de_pantallas_esta_en_la_lista_cerrada():
    assert RUTA_MAPA in ARCHIVOS_RAIZ


# #328 (mapa): la pregunta de turnos y ganancias recupera la seccion "Turnos del trabajador"
def test_pregunta_de_turnos_recupera_la_pantalla_de_turnos_del_trabajador():
    fuente = MarkdownKnowledgeSource(DOCS_REALES)

    resultado = fuente.find_relevant(
        "como puedo ver mis turnos y lo que gano por cada uno", AssistantRole.WORKER
    )

    assert resultado, "ningun fragmento devuelto: el mapa no esta en la lista cerrada"
    secciones = [texto for texto in resultado if texto.startswith("Turnos del trabajador (ruta /list)")]
    assert len(secciones) == 1
    assert "importe" in secciones[0]


# #328 (mapa): la fuente incluye el mapa de pantallas y devuelve el fragmento con su ruta
def test_fuente_incluye_el_mapa_y_devuelve_la_ruta_del_calendario(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "producto" / "mapa-de-pantallas.md",
        "## Pantalla\n\nCalendario ruta /calendar del trabajador\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("calendario trabajador", AssistantRole.WORKER)

    assert any("/calendar" in fragmento for fragmento in resultado)


# #328 (mapa): la lista es cerrada, solo se lee el mapa; producto/otro.md junto a el no se lee
def test_otro_fichero_de_producto_no_se_lee(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "producto" / "mapa-de-pantallas.md",
        "## Pantalla\n\nCalendario ruta /calendar del trabajador\n",
    )
    _escribir(docs / "producto" / "otro.md", "## Otro\n\nZanahorias silvestres del glaciar\n")

    fuente = MarkdownKnowledgeSource(docs)
    # Control: el mapa si se lee, asi la ausencia de resultados para otro.md es significativa
    assert fuente.find_relevant("calendario trabajador", AssistantRole.WORKER)

    assert fuente.find_relevant("glaciar", AssistantRole.WORKER) == []


# #328 (mapa): toda ruta citada en el mapa existe como page.tsx bajo frontend/src/app/(app)
def test_rutas_citadas_en_el_mapa_existen_en_el_frontend():
    texto = MAPA_REAL.read_text(encoding="utf-8")
    rutas = sorted(set(RE_RUTA_MAPA.findall(texto)))
    # Control: el mapa cita rutas; sin esto el test pasaria sin comprobar nada
    assert rutas

    faltan = [
        ruta
        for ruta in rutas
        if not (APP_FRONTEND / ruta.lstrip("/") / "page.tsx").is_file()
    ]

    assert not faltan, f"rutas del mapa sin page.tsx: {faltan}"


# #328 (mapa): cada seccion del mapa que cita una ruta cabe en 800 caracteres
def test_secciones_con_ruta_caben_en_800_caracteres():
    titulos = _titulos_del_mapa()
    fragmentos = MarkdownKnowledgeSource(DOCS_REALES)._cargar()
    del_mapa = [
        fragmento.texto
        for fragmento in fragmentos
        if any(fragmento.texto.startswith(titulo + ": ") for titulo in titulos)
    ]
    # Control: hay secciones del mapa cargadas; sin esto el test pasaria vacio
    assert del_mapa, "ninguna seccion del mapa cargada por la fuente"

    con_ruta = [texto for texto in del_mapa if "ruta /" in texto or "(`/" in texto]
    assert con_ruta

    demasiado_largas = [(len(texto), texto[:60]) for texto in con_ruta if len(texto) > LIMITE_FRAGMENTO]
    assert not demasiado_largas, f"secciones de mas de {LIMITE_FRAGMENTO} caracteres: {demasiado_largas}"


# #429 (mapa): cada pregunta "donde hago X" recupera en los 2 primeros resultados la seccion
# del mapa de pantallas correspondiente (prefijo de titulo, con o sin "(ruta ...)").
PREGUNTAS_MAPA = [
    (AssistantRole.WORKER, "donde veo mis turnos y lo que gano por cada uno", "Turnos del trabajador"),
    (AssistantRole.WORKER, "como veo mi calendario de turnos", "Calendario del trabajador"),
    (AssistantRole.WORKER, "donde cambio mi contrasena", "Perfil"),
    (AssistantRole.WORKER, "donde activo la verificacion en dos pasos", "Perfil"),
    (AssistantRole.WORKER, "como descargo un informe de mis turnos en pdf", "Informes del trabajador"),
    (AssistantRole.WORKER, "donde consulto el parte diario de la empresa", "Parte diario del trabajador"),
    (AssistantRole.WORKER, "como llego al asistente desde el movil", "Menus y navegacion"),
    (AssistantRole.MANAGER, "donde anado un turno al equipo", "Calendario del gestor"),
    (AssistantRole.MANAGER, "donde invito a un trabajador por correo", "Usuarios de la empresa"),
    (AssistantRole.MANAGER, "donde exporto la facturacion del mes", "Facturacion"),
    (AssistantRole.MANAGER, "como envio un aviso a todo el equipo", "Avisos al equipo"),
    (AssistantRole.MANAGER, "donde cambio los tipos de turno de la empresa", "Ajustes de la empresa"),
    (AssistantRole.PLATFORM_ADMIN, "donde veo el registro de auditoria", "Auditoria"),
    (AssistantRole.PLATFORM_ADMIN, "donde suspendo una empresa", "Gestion de empresas"),
]


@pytest.mark.parametrize(("rol", "pregunta", "prefijo"), PREGUNTAS_MAPA, ids=[p for _, p, _ in PREGUNTAS_MAPA])
def test_pregunta_donde_hago_x_recupera_la_seccion_correcta(rol, pregunta, prefijo):
    # #429 (mapa): la seccion esperada aparece entre los 2 primeros resultados de find_relevant
    resultados = MarkdownKnowledgeSource(DOCS_REALES).find_relevant(pregunta, rol)

    top_dos = resultados[:2]
    encontrado = any(
        texto.startswith(f"{prefijo} (ruta") or texto.startswith(prefijo) for texto in top_dos
    )
    resumen = [texto[:60] for texto in resultados]
    assert encontrado, (
        f"pregunta: {pregunta!r}; esperado prefijo {prefijo!r} en los 2 primeros resultados; "
        f"resultados (60 caracteres): {resumen}"
    )


# ---------------------------------------------------------------------------
# #621 (respuestas claras): el mapa filtra por rol. Las secciones de gestor y de administrador de
# plataforma (incluido su texto propio) no llegan a un trabajador; las de administrador no llegan a un gestor.
# El mapa real se copia a tmp_path para que los fragmentos de otros ficheros de docs/ no entren en la cuenta.
# ---------------------------------------------------------------------------

PREGUNTAS_SOLO_GESTOR_O_PA = [
    "donde veo los usuarios de la empresa",
    "como invito a un trabajador por correo",
    "donde veo la facturacion del mes",
    "donde consulto los informes de la empresa",
    "donde veo el calendario del gestor",
    "donde envio un aviso al equipo",
    "donde cambio los ajustes de la empresa",
    "donde veo el dashboard del gestor",
    "donde veo la auditoria de la plataforma",
    "donde suspendo una empresa",
    "donde veo los modulos y suscripciones",
    "donde veo los reportes de soporte",
    "donde veo las notificaciones del administrador",
    "donde veo el informe de uso mensual",
    "donde veo los usuarios de la plataforma",
    "donde veo el parte diario de la empresa",
]


def _mapa_real_en(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    _escribir(docs / RUTA_MAPA, MAPA_REAL.read_text(encoding="utf-8"))
    return docs


# #621 (roles): ningun fragmento del mapa para un trabajador contiene rutas de gestor ni de administrador
@pytest.mark.parametrize("pregunta", PREGUNTAS_SOLO_GESTOR_O_PA, ids=PREGUNTAS_SOLO_GESTOR_O_PA)
def test_trabajador_no_recibe_rutas_de_gestor_ni_de_administrador(tmp_path, pregunta):
    fuente = MarkdownKnowledgeSource(_mapa_real_en(tmp_path))

    resultados = fuente.find_relevant(pregunta, AssistantRole.WORKER)

    for texto in resultados:
        assert "/manager/" not in texto, texto[:120]
        assert "/admin/" not in texto, texto[:120]


# #621 (roles): ningun fragmento del mapa para un gestor contiene rutas de administrador de plataforma
@pytest.mark.parametrize("pregunta", PREGUNTAS_SOLO_GESTOR_O_PA, ids=PREGUNTAS_SOLO_GESTOR_O_PA)
def test_gestor_no_recibe_rutas_de_administrador(tmp_path, pregunta):
    fuente = MarkdownKnowledgeSource(_mapa_real_en(tmp_path))

    resultados = fuente.find_relevant(pregunta, AssistantRole.MANAGER)

    for texto in resultados:
        assert "/admin/" not in texto, texto[:120]


# #621 (roles): comprobacion de que las preguntas del trabajador sí tocan secciones de gestor o admin
# para un rol que si puede verlas; sin esto, el filtro podria pasar en vacio.
@pytest.mark.parametrize(
    ("rol", "pregunta", "ruta"),
    [
        (AssistantRole.MANAGER, "donde veo los usuarios de la empresa", "/manager/users"),
        (AssistantRole.PLATFORM_ADMIN, "donde suspendo una empresa", "/admin/companies"),
    ],
)
def test_rol_con_acceso_recibe_la_ruta_de_su_seccion(tmp_path, rol, pregunta, ruta):
    fuente = MarkdownKnowledgeSource(_mapa_real_en(tmp_path))

    resultados = fuente.find_relevant(pregunta, rol)

    assert any(ruta in texto for texto in resultados), [texto[:60] for texto in resultados]


def _mapa_con_marcas(tmp_path: Path) -> Path:
    docs = tmp_path / "docs"
    _escribir(
        docs / RUTA_MAPA,
        "## Trabajador\n\n"
        "### Turnos del trabajador (ruta /list)\n\n"
        "Turnos propios del trabajador con su importe.\n\n"
        "## Gestor (manager)\n\n"
        "Texto propio del gestor con la marca GESTOR_PROPIO para invitar miembros a la empresa.\n\n"
        "### Usuarios de la empresa (ruta /manager/users)\n\n"
        "Invitar miembros de la empresa por correo.\n\n"
        "## Administrador de plataforma\n\n"
        "Texto propio del administrador con la marca ADMIN_PROPIO para suspender empresas.\n\n"
        "### Gestion de empresas (ruta /admin/companies)\n\n"
        "Suspender empresas de la plataforma.\n",
    )
    return docs


# #621 (roles): el texto propio del encabezado de gestor no llega a un trabajador
def test_texto_propio_de_gestor_no_llega_a_trabajador(tmp_path):
    fuente = MarkdownKnowledgeSource(_mapa_con_marcas(tmp_path))
    pregunta = "invitar miembros a la empresa"

    assert any("GESTOR_PROPIO" in t for t in fuente.find_relevant(pregunta, AssistantRole.MANAGER))

    resultados = fuente.find_relevant(pregunta, AssistantRole.WORKER)
    assert not any("GESTOR_PROPIO" in t or "Invitar miembros" in t for t in resultados)


# #621 (roles): el texto propio del encabezado de administrador no llega a un gestor
def test_texto_propio_de_administrador_no_llega_a_gestor(tmp_path):
    fuente = MarkdownKnowledgeSource(_mapa_con_marcas(tmp_path))
    pregunta = "suspender empresas de la plataforma"

    assert any("ADMIN_PROPIO" in t for t in fuente.find_relevant(pregunta, AssistantRole.PLATFORM_ADMIN))

    resultados = fuente.find_relevant(pregunta, AssistantRole.MANAGER)
    assert not any("ADMIN_PROPIO" in t or "/admin/" in t or "Suspender empresas" in t for t in resultados)


# #621 (roles): el administrador de plataforma ve todas las secciones, incluidas las de gestor y admin
def test_administrador_de_plataforma_ve_secciones_de_gestor_y_de_admin(tmp_path):
    fuente = MarkdownKnowledgeSource(_mapa_con_marcas(tmp_path))

    resultados = fuente.find_relevant("invitar miembros suspender empresas plataforma", AssistantRole.PLATFORM_ADMIN)

    assert any("GESTOR_PROPIO" in t for t in resultados)
    assert any("ADMIN_PROPIO" in t for t in resultados)


# #621 (roles): el trabajador sigue recibiendo sus propias secciones (el filtro no lo deja sin nada)
def test_trabajador_sigue_recibiendo_sus_secciones(tmp_path):
    fuente = MarkdownKnowledgeSource(_mapa_con_marcas(tmp_path))

    resultados = fuente.find_relevant("turnos propios del trabajador con importe", AssistantRole.WORKER)

    assert any(t.startswith("Turnos del trabajador (ruta /list)") for t in resultados)
