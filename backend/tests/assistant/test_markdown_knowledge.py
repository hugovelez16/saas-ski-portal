"""Fuente de conocimiento del asistente sobre markdown (#252, #619): find_relevant y build_knowledge_source.

Reglas: #252 (fuentes de conocimiento) y #619 (corpus del asistente: lista cerrada de dominio, solo filas de
regla, saneado de texto, tablas fuera de dominio, texto antes del primer encabezado y limite de fragmento).
R-ACC-06 es la regla de ejemplo que fija el formato de fila de tabla `| ID | Regla | Estado | Origen | Codigo |`.
Los documentos se montan en tmp_path; los tests que leen docs/ reales solo comprueban la lista de ficheros.
"""

import builtins
import os
import re
from pathlib import Path

import pytest
from src.assistant.domain.assistant import AssistantRole
from src.assistant.infrastructure import markdown_knowledge
from src.assistant.infrastructure.markdown_knowledge import (
    ARCHIVOS_RAIZ,
    MarkdownKnowledgeSource,
    build_knowledge_source,
)

SUFIJO_OBJETIVO = " (regla objetivo, aun no implementada)"
SUFIJO_ROL = " (accion exclusiva de gestor o administrador; no disponible para tu rol)"
CABECERA = "| ID | Regla | Estado | Origen | Codigo |\n|----|-------|--------|--------|--------|\n"
DOCS_REALES = Path(__file__).resolve().parents[3] / "docs"
CODIGOS_HTTP = ["200", "201", "204", "400", "401", "403", "404", "409", "422", "429", "500"]
# #619 (punto 1): lista cerrada de ficheros de dominio/ que se leen
DOMINIO_ESPERADO = (
    "dominio/acceso.md",
    "dominio/auditoria.md",
    "dominio/empresa.md",
    "dominio/membresia.md",
    "dominio/modulo.md",
    "dominio/tarifa.md",
    "dominio/turno.md",
)
# #765: ficheros de dominio/ que el asistente no lee (claims, casos limite y limites tecnicos de entrada)
# #767: los ficheros nuevos de avisos, soporte y asistente no se anaden a las fuentes del asistente
DOMINIO_NO_LEIDO = (
    "dominio/acceso-casos.md",
    "dominio/acceso-entrada.md",
    "dominio/asistente.md",
    "dominio/aviso.md",
    "dominio/aviso-plataforma.md",
    "dominio/soporte.md",
)


def _fila(
    id_: str,
    regla: str,
    estado: str = "Vigente",
    origen: str = "Dominio",
    codigo: str = "src/work_log/domain/jornada.py",
) -> str:
    return f"| {id_} | {regla} | {estado} | {origen} | {codigo} |\n"


def _tabla(*filas: str) -> str:
    return CABECERA + "".join(filas)


def _escribir(ruta: Path, contenido: str) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(contenido, encoding="utf-8")


def _docs_basicos(tmp_path: Path, contenido_acceso: str) -> Path:
    docs = tmp_path / "docs"
    _escribir(docs / "dominio" / "acceso.md", contenido_acceso)
    return docs


def _norm(texto: str) -> str:
    """Colapsa los espacios: un parentesis quitado no debe dejar huecos dobles que cuenten como diferencia."""
    return " ".join(texto.split())


# #252 (fuentes) y #619 (punto 2): R-ACC-06 devuelve solo el texto de la regla, sin el identificador
def test_r_acc_06_devuelve_solo_el_texto_de_la_regla(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El trabajador solo ve sus jornadas"]
    assert "R-ACC-06" not in resultado[0]


# #252 (fuentes): R-ACC-06 con Codigo que empieza por "objetivo" se marca como regla objetivo
def test_r_acc_06_marca_regla_objetivo_por_codigo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", codigo="objetivo: fase 2")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El trabajador solo ve sus jornadas" + SUFIJO_OBJETIVO]


# #252 (fuentes): la palabra "objetivo" en Codigo se busca sin distinguir mayusculas
def test_r_acc_06_marca_objetivo_sin_distinguir_mayusculas(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", codigo="Objetivo: pendiente")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado[0].endswith(SUFIJO_OBJETIVO)


# #252 (fuentes): R-ACC-06 con Estado Abierto se marca como regla objetivo
def test_r_acc_06_marca_regla_objetivo_por_estado_abierto(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", estado="Abierto")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El trabajador solo ve sus jornadas" + SUFIJO_OBJETIVO]


# #252 (fuentes): R-ACC-06 implementada (Vigente y codigo real) no lleva sufijo de objetivo
def test_r_acc_06_regla_implementada_no_lleva_sufijo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", codigo="src/work_log/x.py")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El trabajador solo ve sus jornadas"]
    assert "objetivo" not in resultado[0]


# #252 (fuentes): las reglas con Estado Retirada se omiten
def test_r_acc_06_omite_reglas_retiradas(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(
            _fila("R-ACC-06", "Regla antigua de jornadas", estado="Retirada"),
            _fila("R-ACC-07", "Regla vigente de jornadas"),
        ),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["Regla vigente de jornadas"]


# #252 (fuentes): la cabecera y la fila separadora de la tabla no son reglas
def test_cabecera_y_separador_no_son_reglas(tmp_path):
    docs = _docs_basicos(tmp_path, _tabla())

    resultado = MarkdownKnowledgeSource(docs).find_relevant(
        "estado origen codigo regla", AssistantRole.PLATFORM_ADMIN
    )

    assert resultado == []


# #252 (fuentes): un worker con una regla que solo cita al manager recibe la advertencia de rol
def test_r_acc_07_worker_con_regla_solo_manager_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.WORKER)

    assert resultado == ["Solo el manager ajusta jornadas" + SUFIJO_ROL]


# #252 (fuentes): un worker con una regla que cita al PA recibe la advertencia (palabra PA, ruta /admin/ o nombre)
@pytest.mark.parametrize(
    "regla",
    [
        "Solo el PA ajusta jornadas",
        "Solo el administrador de plataforma ajusta jornadas",
        "Solo la ruta /admin/ ajusta jornadas",
    ],
    ids=["palabra_pa", "administrador_de_plataforma", "ruta_admin"],
)
def test_r_acc_07_worker_con_regla_de_pa_lleva_advertencia(tmp_path, regla):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-07", regla)))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.WORKER)

    assert resultado == [regla + SUFIJO_ROL]


# #252 (fuentes): un worker con una regla que menciona worker no recibe advertencia aunque cite al manager
def test_r_acc_07_worker_con_regla_que_cita_worker_no_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "El worker registra jornadas y el manager las revisa")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("registra jornadas", AssistantRole.WORKER)

    assert resultado == ["El worker registra jornadas y el manager las revisa"]


# #252 (fuentes): un manager con una regla solo de PA recibe la advertencia de rol
def test_r_acc_07_manager_con_regla_solo_pa_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el administrador de plataforma ajusta jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.MANAGER)

    assert resultado == ["Solo el administrador de plataforma ajusta jornadas" + SUFIJO_ROL]


# #252 (fuentes): un manager con una regla que cita manager no recibe advertencia
def test_r_acc_07_manager_con_regla_de_manager_no_lleva_advertencia(tmp_path):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.MANAGER)

    assert resultado == ["Solo el manager ajusta jornadas"]


# #252 (fuentes): el administrador de plataforma nunca recibe la advertencia de rol
def test_r_acc_07_platform_admin_nunca_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(
            _fila("R-ACC-07", "Solo el administrador de plataforma ajusta jornadas"),
            _fila("R-ACC-08", "Solo el manager ajusta jornadas"),
        ),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == [
        "Solo el administrador de plataforma ajusta jornadas",
        "Solo el manager ajusta jornadas",
    ]
    assert not any(SUFIJO_ROL in fragmento for fragmento in resultado)


# #252 (fuentes): el sufijo de rol va antes del sufijo de objetivo cuando ambos aplican
def test_r_acc_07_sufijo_de_rol_precede_al_de_objetivo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas", estado="Abierto")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.WORKER)

    assert resultado == ["Solo el manager ajusta jornadas" + SUFIJO_ROL + SUFIJO_OBJETIVO]


# #252 (fuentes): los fragmentos se ordenan por puntuacion descendente y, en empate, por orden de aparicion
def test_relevancia_ordena_por_puntuacion_y_empate_por_aparicion(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(
            _fila("R-ACC-01", "La jornada del trabajador"),
            _fila("R-ACC-02", "Jornada diaria: cada jornada se cierra al final"),
            _fila("R-ACC-03", "Las reservas se cancelan"),
            _fila("R-ACC-05", "Una jornada tiene un inicio"),
        ),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == [
        "Jornada diaria: cada jornada se cierra al final",
        "La jornada del trabajador",
        "Una jornada tiene un inicio",
    ]


# #252 (fuentes): una pregunta sin palabras utiles (menos de 4 letras o stopwords) no devuelve nada
def test_pregunta_sin_palabras_utiles_devuelve_lista_vacia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("a y o de la", AssistantRole.WORKER)

    assert resultado == []


# #252 (fuentes): una pregunta vacia no devuelve nada
def test_pregunta_vacia_devuelve_lista_vacia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas")),
    )

    assert MarkdownKnowledgeSource(docs).find_relevant("", AssistantRole.WORKER) == []


# #252 (fuentes): max_fragments limita el numero de fragmentos devueltos
def test_limite_max_fragments(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(
            _fila("R-ACC-01", "La jornada uno"),
            _fila("R-ACC-02", "La jornada dos"),
            _fila("R-ACC-03", "La jornada tres"),
            _fila("R-ACC-04", "La jornada cuatro"),
        ),
    )

    resultado = MarkdownKnowledgeSource(docs, max_fragments=2).find_relevant(
        "jornada", AssistantRole.PLATFORM_ADMIN
    )

    assert len(resultado) == 2


# #252 (fuentes): max_fragment_chars trunca cada fragmento y lo termina en "..."
def test_limite_max_fragment_chars_trunca_con_puntos_suspensivos(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-01", "jornada " * 200)),
    )

    resultado = MarkdownKnowledgeSource(docs, max_fragment_chars=50).find_relevant(
        "jornada", AssistantRole.PLATFORM_ADMIN
    )

    assert len(resultado) == 1
    assert len(resultado[0]) <= 50
    assert resultado[0].endswith("...")


# #252 (fuentes): max_total_chars corta la suma de longitudes de los fragmentos devueltos
def test_limite_max_total_chars(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(
            _fila("R-ACC-01", "La jornada uno de tres"),
            _fila("R-ACC-02", "La jornada dos de tres"),
            _fila("R-ACC-03", "La jornada tres de tres"),
        ),
    )
    fuente_sin_limite = MarkdownKnowledgeSource(docs).find_relevant(
        "jornada", AssistantRole.PLATFORM_ADMIN
    )
    assert len(fuente_sin_limite) == 3
    assert sum(len(f) for f in fuente_sin_limite) > 60

    resultado = MarkdownKnowledgeSource(docs, max_total_chars=60).find_relevant(
        "jornada", AssistantRole.PLATFORM_ADMIN
    )

    assert len(resultado) >= 1
    assert sum(len(f) for f in resultado) <= 60


# #619 (punto 1): la lista de ficheros de dominio es cerrada y tiene exactamente estos siete ficheros
def test_archivos_dominio_es_la_lista_cerrada():
    assert markdown_knowledge.ARCHIVOS_DOMINIO == DOMINIO_ESPERADO
    assert ARCHIVOS_RAIZ == (
        "glosario.md",
        "planes-y-precios.md",
        "producto/mapa-de-pantallas.md",
        "producto/preguntas-frecuentes.md",
    )


# #619 (punto 1): en docs/ reales, dominio/*.md salvo README.md coincide con la lista cerrada mas los no leidos
def test_docs_reales_dominio_coincide_con_archivos_dominio():
    hallados = {f"dominio/{ruta.name}" for ruta in (DOCS_REALES / "dominio").glob("*.md") if ruta.name != "README.md"}

    assert hallados == set(DOMINIO_ESPERADO) | set(DOMINIO_NO_LEIDO)


# #252 (fuentes) y #619 (punto 1): allowlist cerrada. dominio/README.md y dominio/otro.md no se leen nunca
def test_allowlist_no_lee_ficheros_fuera_de_la_lista(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    fuera = tmp_path / "fuera.md"
    _escribir(docs / "dominio" / "acceso.md", _tabla(_fila("R-ACC-01", "La jornada de acceso")))
    _escribir(docs / "dominio" / "otro.md", _tabla(_fila("R-OTR-01", "Otra jornada no permitida")))
    _escribir(docs / "dominio" / "README.md", _tabla(_fila("R-RDM-01", "Regla del readme jornada")))
    _escribir(docs / "glosario.md", "## Jornada\n\nLa jornada es el turno de trabajo.\n")
    _escribir(docs / "planes-y-precios.md", "## Planes\n\nIncluye la jornada de prueba.\n")
    _escribir(docs / "secreto.md", "## Secreto\n\nLa jornada secreta no debe salir.\n")
    _escribir(docs / "dominio" / "sub" / "x.md", _tabla(_fila("R-SUB-01", "Regla de subcarpeta jornada")))
    _escribir(fuera, _tabla(_fila("R-FUERA-01", "Regla externa jornada")))
    (docs / "dominio" / "enlace.md").symlink_to(fuera)

    lecturas = _espiar_lecturas_md(monkeypatch)

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    permitidos = {(docs / nombre).resolve() for nombre in (*DOMINIO_ESPERADO, *ARCHIVOS_RAIZ)}
    # Control positivo: el espia ve las lecturas reales de los ficheros permitidos
    assert any(ruta.name == "acceso.md" for ruta in lecturas)
    # Ninguna lectura sale de la lista: ni dominio/README.md, ni dominio/otro.md, ni secreto.md, ni subcarpetas,
    # ni el symlink hacia fuera
    assert set(lecturas) <= permitidos
    assert not any(ruta.name in {"README.md", "otro.md", "secreto.md", "x.md", "fuera.md"} for ruta in lecturas)
    # Contenido: solo los ficheros de la lista aportan fragmentos
    assert "La jornada de acceso" in resultado
    assert not any("Otra jornada" in fragmento for fragmento in resultado)
    assert not any("readme" in fragmento for fragmento in resultado)
    assert not any("subcarpeta" in fragmento for fragmento in resultado)
    assert not any("Regla externa" in fragmento for fragmento in resultado)
    assert not any("secreta" in fragmento for fragmento in resultado)
    assert any("turno de trabajo" in fragmento for fragmento in resultado)


def _espiar_lecturas_md(monkeypatch) -> list[Path]:
    """Registra (resueltas) las rutas .md abiertas por Path.read_text, Path.open y builtins.open."""
    lecturas: list[Path] = []
    original_read_text = Path.read_text
    original_path_open = Path.open
    original_builtin_open = builtins.open

    def registrar(ruta) -> None:
        ruta_path = Path(os.fspath(ruta))
        if ruta_path.suffix == ".md":
            lecturas.append(ruta_path.resolve())

    def read_text_espia(self, *args, **kwargs):
        registrar(self)
        return original_read_text(self, *args, **kwargs)

    def path_open_espia(self, *args, **kwargs):
        registrar(self)
        return original_path_open(self, *args, **kwargs)

    def builtin_open_espia(file, *args, **kwargs):
        if isinstance(file, (str, os.PathLike)):
            registrar(file)
        return original_builtin_open(file, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text_espia)
    monkeypatch.setattr(Path, "open", path_open_espia)
    monkeypatch.setattr(builtins, "open", builtin_open_espia)
    return lecturas


# #619 (punto 2): en dominio/ solo salen las filas de regla; no hay texto de seccion ni tablas de campos
def test_dominio_solo_devuelve_filas_de_regla(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        "# Turno\n\n"
        "## Campos\n\n"
        "| Campo | Tipo | Obligatorio | Descripcion |\n"
        "|---|---|---|---|\n"
        "| `work_logs.hours` | numerico | Si | Horas del turno del miembro |\n\n"
        "## Reglas\n\n" + _tabla(_fila("R-TUR-01", "El turno guarda las horas trabajadas")) + "\n"
        "## Casos limite\n\n"
        "Un turno sin horas no se guarda.\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("horas del turno", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El turno guarda las horas trabajadas"]


# #619 (punto 2): una fila de dominio con menos de 5 celdas no es regla y no se devuelve
def test_dominio_omite_filas_cortas_que_no_son_regla(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        "## Reglas\n\n"
        "| ID | Regla | Estado |\n|---|---|---|\n"
        "| R-TUR-02 | Regla corta del turno | Cerrado |\n"
        + _tabla(_fila("R-TUR-03", "El turno de la jornada queda registrado")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("turno jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["El turno de la jornada queda registrado"]


# #619 (punto 2): una fila de 4 columnas (sin Codigo) es regla
def test_dominio_acepta_filas_de_regla_sin_columna_codigo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        "| ID | Regla | Estado | Origen |\n|---|---|---|---|\n"
        "| R-TUR-23 | Los turnos que se solapan estan permitidos | Cerrado | O3 |\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("turnos solapan", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["Los turnos que se solapan estan permitidos"]


# #619 (punto 3): no se corta en frases dentro de comillas, backticks ni parentesis
@pytest.mark.parametrize(
    "cita",
    ['"Cuenta desactivada. Contacta con soporte"', "`aviso. soporte; fin`", "(cuenta cerrada; soporte)"],
    ids=["comillas", "backticks", "parentesis"],
)
def test_no_corta_frases_dentro_de_comillas_backticks_ni_parentesis(tmp_path, cita):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-10", f"El acceso muestra {cita}. Responde con 409")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("acceso muestra", AssistantRole.PLATFORM_ADMIN)

    assert resultado == [f"El acceso muestra {cita}."]


# #619 (punto 3): si se descarta el inicio de una oracion, no queda su continuacion a media frase
def test_no_deja_clausulas_sin_el_inicio_de_la_oracion(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-11", "Responde con 409; la jornada no cambia. La jornada queda registrada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["La jornada queda registrada"]


# #619 (punto 3): ningun fragmento del corpus real lleva marcas internas, sea cual sea el rol
def test_corpus_real_sin_marcas_internas():
    fragmentos = MarkdownKnowledgeSource(DOCS_REALES)._cargar()
    marcas = re.compile(r"R-[A-Z<]|409|503|per_unit|/api/|/v2/|GET /|POST /")

    textos = {markdown_knowledge._mostrar(f, rol, 100_000) for f in fragmentos for rol in AssistantRole}

    assert fragmentos
    assert [texto for texto in textos if marcas.search(texto)] == []


# #619 (punto 3): referencias a familias de reglas y codigos HTTP
@pytest.mark.parametrize(
    "marca",
    ["`R-MOD`", "R-TAR-*", "R-<XXX>", "202", "405", "410", "413", "415", "502", "503", "409 dias"],
)
def test_referencias_de_familia_y_codigos_http_no_salen(tmp_path, marca):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-13", f"La jornada queda registrada. Aplica {marca} aqui")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["La jornada queda registrada."]


# #619 (punto 3): un parentesis con una familia de reglas se quita entero
def test_parentesis_con_familia_de_reglas_se_quita(tmp_path):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-13", "La jornada queda registrada (regla de `R-TUR`, #68)")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["La jornada queda registrada"]


# #619 (punto 3): las cifras de limites e importes no son codigos HTTP
@pytest.mark.parametrize(
    "limite",
    ["200 €", "500 caracteres", "200 filas", "200 turnos", "400 dias", "200 miembros", "500 elementos", "de 1 a 200"],
)
def test_cifras_de_limites_se_conservan(tmp_path, limite):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-14", f"La jornada admite {limite} como tope")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == [f"La jornada admite {limite} como tope"]


# #619 (punto 1): una subcarpeta que es symlink no se lee
@pytest.mark.parametrize("nombre", ["dominio/acceso.md", "producto/mapa-de-pantallas.md"])
def test_subcarpeta_symlink_no_se_lee(tmp_path, nombre):
    docs = tmp_path / "docs"
    docs.mkdir()
    carpeta, fichero = nombre.split("/")
    contenido = "## Aviso\n\nLa jornada externa.\n" + _tabla(_fila("R-ACC-15", "La jornada externa"))
    _escribir(tmp_path / "fuera" / fichero, contenido)
    (docs / carpeta).symlink_to(tmp_path / "fuera")

    assert MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN) == []


# #619 (punto 2): un texto de seccion de dominio (aunque sea de una seccion de reglas) no se devuelve
def test_dominio_no_devuelve_texto_de_seccion(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        "## Reglas\n\nUn turno sin horas no se guarda nunca.\n\n"
        + _tabla(_fila("R-TUR-04", "El turno se cierra con la jornada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("turno horas guarda", AssistantRole.PLATFORM_ADMIN)

    assert not any("Un turno sin horas" in fragmento for fragmento in resultado)
    assert not any("Reglas" in fragmento for fragmento in resultado)


# #619 (punto 3): un parentesis con referencia R-XXX-nn se quita y el resto de la frase se conserva
def test_parentesis_con_referencia_r_se_quita(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-05", "La jornada se cierra al final (R-TUR-03) y queda registrada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "R-" not in resultado[0]
    assert "La jornada se cierra al final y queda registrada" in _norm(resultado[0])


# #619 (punto 3): un parentesis con codigo HTTP se quita
@pytest.mark.parametrize("codigo", CODIGOS_HTTP)
def test_parentesis_con_codigo_http_se_quita(tmp_path, codigo):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-06", f"El cambio se rechaza (codigo {codigo}) y queda registrado")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("cambio rechaza", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert codigo not in resultado[0]
    assert "El cambio se rechaza" in resultado[0]
    assert "queda registrado" in resultado[0]


# #619 (punto 3): una frase con codigo HTTP fuera de parentesis se descarta; las demas frases se conservan
def test_frase_con_codigo_http_fuera_de_parentesis_se_descarta(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-07", "La jornada se cierra al final. Responde con 409 si ya existe")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "La jornada se cierra al final" in resultado[0]
    assert "409" not in resultado[0]


# #619 (punto 3): si la unica frase de una regla tiene codigo HTTP, el fragmento entero se descarta
def test_regla_solo_con_codigo_http_no_devuelve_fragmento(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-08", "Responde con 409 si ya existe la jornada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == []


# #619 (punto 3): un endpoint entre parentesis se quita
def test_endpoint_entre_parentesis_se_quita(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-09", "La jornada se cierra al final (GET /api/v2/work-logs) y queda registrada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "/api/" not in resultado[0]
    assert "/v2/" not in resultado[0]
    assert "GET" not in resultado[0]
    assert "La jornada se cierra al final" in resultado[0]


# #619 (punto 3): una frase con endpoint o ruta de API fuera de parentesis se descarta
@pytest.mark.parametrize(
    "endpoint",
    [
        "GET /api/v2/turnos",
        "POST /v2/turnos",
        "PATCH /auth/logout",
        "DELETE /admin/impersonate/7",
        "/work-logs/3",
        "/companies/{id}",
    ],
    ids=["get_api", "post_v2", "patch_auth", "delete_impersonate", "work_logs", "companies_param"],
)
def test_frase_con_endpoint_se_descarta(tmp_path, endpoint):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "turno.md",
        _tabla(_fila("R-TUR-10", f"La jornada se cierra con {endpoint} y queda registrada")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado == []


# #619 (punto 3): " si `per_unit` es true" se quita y el resto de la frase se conserva
def test_si_per_unit_es_true_se_quita(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "tarifa.md",
        _tabla(_fila("R-TAR-17", "El plus se cobra por unidad (valor x duracion) si `per_unit` es true")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("plus unidad", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "per_unit" not in resultado[0]
    assert "por unidad" in resultado[0]


# #619 (punto 3): una frase que aun contiene per_unit tras el saneado se descarta
def test_frase_con_per_unit_se_descarta(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "tarifa.md",
        _tabla(_fila("R-TAR-18", "El plus se cobra por unidad. El campo per_unit lo define el tipo")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("plus unidad", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "per_unit" not in resultado[0]
    assert "El plus se cobra por unidad" in resultado[0]


# #619 (punto 3): las rutas de pantalla se conservan
@pytest.mark.parametrize(
    "ruta",
    ["/admin/audit-logs", "/manager/reports", "/list"],
    ids=["admin_audit_logs", "manager_reports", "list"],
)
def test_rutas_de_pantalla_se_conservan(tmp_path, ruta):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "auditoria.md",
        _tabla(_fila("R-AUD-01", f"Consulta la pantalla {ruta} para ver el registro")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("pantalla registro", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert ruta in resultado[0]


# #619 (punto 4): fuera de dominio, cada fila de tabla es un fragmento "titulo: h0: c0; h1: c1"
def test_tabla_fuera_de_dominio_un_fragmento_por_fila(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "glosario.md",
        "## Organizacion\n\n"
        "| Termino | Nombre en codigo | Donde vive | Definicion |\n"
        "|---|---|---|---|\n"
        "| Empresa | `Company` | `backend/models.py` | Escuela cliente |\n"
        "| Manager | `ROLE_MANAGER` | `backend/access_policy.py` | Rol que lleva la operativa |\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("escuela", AssistantRole.PLATFORM_ADMIN)

    # Las columnas "Nombre en codigo" y "Donde vive" se omiten; el resto de la fila va en un solo fragmento
    assert resultado == ["Organizacion: Termino: Empresa; Definicion: Escuela cliente"]


# #619 (punto 4): en planes-y-precios, cada valor de la fila lleva el nombre de su columna (Pista Verde, etc.)
def test_tabla_de_planes_cada_valor_lleva_el_nombre_de_su_columna(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "planes-y-precios.md",
        "## Planes\n\n"
        "| | Pista Verde | Pista Azul | Pista Roja |\n"
        "|---|---|---|---|\n"
        "| Cuota por mes activo | 129 € | 249 € | 399 € |\n"
        "| Monitores incluidos | 10 | 25 | 50 |\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("cuota", AssistantRole.MANAGER)

    assert resultado == ["Planes: Cuota por mes activo; Pista Verde: 129 €; Pista Azul: 249 €; Pista Roja: 399 €"]
    assert "Pista Verde: 129 €" in resultado[0]
    assert "Pista Azul: 249 €" in resultado[0]


# #619 (punto 4): el texto libre de una seccion con tabla sigue siendo un solo fragmento, sin las filas
def test_seccion_con_tabla_y_texto_conserva_el_texto_como_fragmento(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "glosario.md",
        "## Organizacion\n\n"
        "| Termino | Nombre en codigo | Donde vive | Definicion |\n"
        "|---|---|---|---|\n"
        "| Empresa | `Company` | `backend/models.py` | Escuela cliente |\n\n"
        "Texto libre de la seccion sobre la escuela.\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("libre seccion", AssistantRole.PLATFORM_ADMIN)

    assert len(resultado) == 1
    assert "Texto libre de la seccion" in resultado[0]
    assert "Termino" not in resultado[0]


# #619 (punto 5): el texto antes del primer encabezado no se carga en un fichero que no es planes-y-precios
def test_texto_antes_del_primer_encabezado_no_se_carga(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "glosario.md",
        "Introduccion general sin titulo.\n\n## Jornada\n\nLa jornada es el turno de trabajo.\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("introduccion jornada", AssistantRole.PLATFORM_ADMIN)

    assert not any("Introduccion general" in fragmento for fragmento in resultado)
    assert any("turno de trabajo" in fragmento for fragmento in resultado)


# #619 (punto 5): planes-y-precios.md si carga el texto anterior al primer encabezado
def test_planes_y_precios_carga_el_texto_antes_del_primer_encabezado(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "planes-y-precios.md",
        "# Planes y precios publicos\n\nCondiciones comerciales de la landing.\n\n## Planes\n\nLos planes llevan nombre de color.\n",
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("condiciones comerciales landing", AssistantRole.MANAGER)

    assert any("Condiciones comerciales de la landing" in fragmento for fragmento in resultado)


# #790: las filas de catalogo de eventos de auditoria (texto que empieza por `accion.nombre`:) no son reglas de producto
# y no se indexan; una fila normal que cita una accion a mitad de texto si se devuelve. Rol manager, dos ficheros.
def test_manager_filas_de_catalogo_de_auditoria_no_se_indexan(tmp_path):
    docs = tmp_path / "docs"
    _escribir(
        docs / "dominio" / "auditoria.md",
        _tabla(
            _fila("R-AUD-30", "`member.invitation_cancelled`: cancelacion de una invitacion"),
            _fila("R-AUD-31", "`member.added` y `member.reactivated`: alta de un miembro tras una invitacion"),
        ),
    )
    _escribir(
        docs / "dominio" / "membresia.md",
        _tabla(
            _fila("R-MEM-21", "Invitar se audita como `member.invited` y el miembro recibe el aviso"),
            _fila("R-MEM-22", "`users.has_password` indica si el miembro tiene clave tras la invitacion"),
        ),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant(
        "cancelacion invitacion alta miembro", AssistantRole.MANAGER
    )

    assert any("users.has_password" in fragmento for fragmento in resultado)

    assert not any("cancelacion de una invitacion" in fragmento for fragmento in resultado)
    assert not any("alta de un miembro" in fragmento for fragmento in resultado)
    assert not any(fragmento.startswith("`member.") for fragmento in resultado)
    assert any("Invitar se audita como `member.invited`" in fragmento for fragmento in resultado)


# #619 (punto 6): el limite por defecto de cada fragmento es de 1200 caracteres
def test_max_fragment_chars_por_defecto_es_1200(tmp_path):
    docs = tmp_path / "docs"
    texto_corto = ("jornada " * 140).strip()  # 1119 caracteres
    texto_largo = ("jornada " * 200).strip()  # 1599 caracteres
    _escribir(docs / "dominio" / "turno.md", _tabla(_fila("R-TUR-11", texto_corto), _fila("R-TUR-12", texto_largo)))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    assert resultado[0] == texto_corto
    assert len(resultado[1]) == 1200
    assert resultado[1].endswith("...")


# #252 (fuentes): build_knowledge_source con ASSISTANT_DOCS_DIR inexistente responde [] sin lanzar
def test_build_knowledge_source_con_directorio_inexistente_responde_vacio(tmp_path):
    fuente = build_knowledge_source({"ASSISTANT_DOCS_DIR": str(tmp_path / "no-existe")})

    assert fuente.find_relevant("jornada", AssistantRole.WORKER) == []


# #252 (fuentes): build_knowledge_source con ASSISTANT_DOCS_DIR valido usa ese directorio
def test_build_knowledge_source_usa_el_directorio_indicado(tmp_path):
    docs = tmp_path / "docs"
    _escribir(docs / "glosario.md", "## Jornada\n\nLa jornada es el turno de trabajo.\n")

    fuente = build_knowledge_source({"ASSISTANT_DOCS_DIR": str(docs)})

    resultado = fuente.find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)
    assert any("turno de trabajo" in fragmento for fragmento in resultado)


# #252 (fuentes): sin ASSISTANT_DOCS_DIR el directorio por defecto es <backend>/knowledge
def test_build_knowledge_source_directorio_por_defecto_es_knowledge_del_backend():
    fuente = build_knowledge_source({})

    backend = Path(__file__).resolve().parents[2]
    assert isinstance(fuente, MarkdownKnowledgeSource)
    assert fuente.docs_dir == backend / "knowledge"
