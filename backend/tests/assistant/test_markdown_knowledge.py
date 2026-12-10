"""Fuente de conocimiento del asistente sobre markdown (#252): find_relevant y build_knowledge_source.

Reglas: #252 (fuentes de conocimiento). R-ACC-06 es la regla de ejemplo que fija el formato de
fila de tabla `| ID | Regla | Estado | Origen | Codigo |`.
Los documentos se montan en tmp_path; ningun test lee el directorio knowledge real.
"""

import builtins
import os
from pathlib import Path

import pytest
from src.assistant.domain.assistant import AssistantRole
from src.assistant.infrastructure.markdown_knowledge import (
    MarkdownKnowledgeSource,
    build_knowledge_source,
)

SUFIJO_OBJETIVO = " (regla objetivo, aun no implementada)"
SUFIJO_ROL = " (accion exclusiva de gestor o administrador; no disponible para tu rol)"
CABECERA = "| ID | Regla | Estado | Origen | Codigo |\n|----|-------|--------|--------|--------|\n"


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


# #252 (fuentes): R-ACC-06 se parsea a [id] + texto, sin las columnas de estado, origen y codigo
def test_r_acc_06_parsea_fila_de_tabla_en_id_y_texto(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["[R-ACC-06] El trabajador solo ve sus jornadas"]


# #252 (fuentes): R-ACC-06 con Codigo que empieza por "objetivo" se marca como regla objetivo
def test_r_acc_06_marca_regla_objetivo_por_codigo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", codigo="objetivo: fase 2")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["[R-ACC-06] El trabajador solo ve sus jornadas" + SUFIJO_OBJETIVO]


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

    assert resultado == ["[R-ACC-06] El trabajador solo ve sus jornadas" + SUFIJO_OBJETIVO]


# #252 (fuentes): R-ACC-06 implementada (Vigente y codigo real) no lleva sufijo de objetivo
def test_r_acc_06_regla_implementada_no_lleva_sufijo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-06", "El trabajador solo ve sus jornadas", codigo="src/work_log/x.py")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornadas", AssistantRole.PLATFORM_ADMIN)

    assert resultado == ["[R-ACC-06] El trabajador solo ve sus jornadas"]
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

    assert resultado == ["[R-ACC-07] Regla vigente de jornadas"]


# #252 (fuentes): la cabecera y la fila separadora de la tabla no son reglas
def test_cabecera_y_separador_no_son_reglas(tmp_path):
    docs = _docs_basicos(tmp_path, _tabla())

    resultado = MarkdownKnowledgeSource(docs).find_relevant(
        "estado origen codigo regla", AssistantRole.PLATFORM_ADMIN
    )

    assert not any(fragmento.startswith("[R-") for fragmento in resultado)


# #252 (fuentes): un worker con una regla que solo cita al manager recibe la advertencia de rol
def test_r_acc_07_worker_con_regla_solo_manager_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.WORKER)

    assert resultado == ["[R-ACC-07] Solo el manager ajusta jornadas" + SUFIJO_ROL]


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

    assert resultado == [f"[R-ACC-07] {regla}" + SUFIJO_ROL]


# #252 (fuentes): un worker con una regla que menciona worker no recibe advertencia aunque cite al manager
def test_r_acc_07_worker_con_regla_que_cita_worker_no_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "El worker registra jornadas y el manager las revisa")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("registra jornadas", AssistantRole.WORKER)

    assert resultado == ["[R-ACC-07] El worker registra jornadas y el manager las revisa"]


# #252 (fuentes): un manager con una regla solo de PA recibe la advertencia de rol
def test_r_acc_07_manager_con_regla_solo_pa_lleva_advertencia(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el administrador de plataforma ajusta jornadas")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.MANAGER)

    assert resultado == ["[R-ACC-07] Solo el administrador de plataforma ajusta jornadas" + SUFIJO_ROL]


# #252 (fuentes): un manager con una regla que cita manager no recibe advertencia
def test_r_acc_07_manager_con_regla_de_manager_no_lleva_advertencia(tmp_path):
    docs = _docs_basicos(tmp_path, _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas")))

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.MANAGER)

    assert resultado == ["[R-ACC-07] Solo el manager ajusta jornadas"]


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
        "[R-ACC-07] Solo el administrador de plataforma ajusta jornadas",
        "[R-ACC-08] Solo el manager ajusta jornadas",
    ]
    assert not any(SUFIJO_ROL in fragmento for fragmento in resultado)


# #252 (fuentes): el sufijo de rol va antes del sufijo de objetivo cuando ambos aplican
def test_r_acc_07_sufijo_de_rol_precede_al_de_objetivo(tmp_path):
    docs = _docs_basicos(
        tmp_path,
        _tabla(_fila("R-ACC-07", "Solo el manager ajusta jornadas", estado="Abierto")),
    )

    resultado = MarkdownKnowledgeSource(docs).find_relevant("ajusta jornadas", AssistantRole.WORKER)

    assert resultado == [
        "[R-ACC-07] Solo el manager ajusta jornadas" + SUFIJO_ROL + SUFIJO_OBJETIVO
    ]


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
        "[R-ACC-02] Jornada diaria: cada jornada se cierra al final",
        "[R-ACC-01] La jornada del trabajador",
        "[R-ACC-05] Una jornada tiene un inicio",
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


# #252 (fuentes): allowlist cerrada: solo dominio/*.md directos, glosario.md y planes-y-precios.md
def test_allowlist_no_lee_ficheros_fuera_de_la_lista(tmp_path, monkeypatch):
    docs = tmp_path / "docs"
    fuera = tmp_path / "fuera.md"
    _escribir(docs / "dominio" / "acceso.md", _tabla(_fila("R-ACC-01", "La jornada de acceso")))
    _escribir(docs / "dominio" / "otro.md", _tabla(_fila("R-OTR-01", "Otra jornada permitida")))
    _escribir(docs / "glosario.md", "## Jornada\n\nLa jornada es el turno de trabajo.\n")
    _escribir(docs / "planes-y-precios.md", "## Planes\n\nIncluye la jornada de prueba.\n")
    _escribir(docs / "secreto.md", "## Secreto\n\nLa jornada secreta no debe salir.\n")
    _escribir(docs / "dominio" / "sub" / "x.md", _tabla(_fila("R-SUB-01", "Regla de subcarpeta jornada")))
    _escribir(fuera, _tabla(_fila("R-FUERA-01", "Regla externa jornada")))
    (docs / "dominio" / "enlace.md").symlink_to(fuera)

    lecturas = _espiar_lecturas_md(monkeypatch)

    resultado = MarkdownKnowledgeSource(docs).find_relevant("jornada", AssistantRole.PLATFORM_ADMIN)

    permitidos = {
        (docs / "dominio" / "acceso.md").resolve(),
        (docs / "dominio" / "otro.md").resolve(),
        (docs / "glosario.md").resolve(),
        (docs / "planes-y-precios.md").resolve(),
    }
    # Control positivo: el espia ve las lecturas reales de los ficheros permitidos
    assert any(ruta.name == "acceso.md" for ruta in lecturas)
    # Ninguna lectura sale de la lista: ni secreto.md, ni dominio/sub/x.md, ni el symlink hacia fuera
    assert set(lecturas) <= permitidos
    assert not any(fragmento.startswith("[R-SUB-01]") for fragmento in resultado)
    assert not any(fragmento.startswith("[R-FUERA-01]") for fragmento in resultado)
    assert not any("secreta" in fragmento for fragmento in resultado)
    # Los ficheros permitidos si aportan contenido
    assert any(fragmento.startswith("[R-OTR-01]") for fragmento in resultado)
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
