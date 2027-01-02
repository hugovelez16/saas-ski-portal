"""Fuente de conocimiento del asistente a partir de los markdown de `knowledge/` (#252).

Lista cerrada (`ARCHIVOS_DOMINIO` y `ARCHIVOS_RAIZ`, relativos a `docs_dir`): nada mas se lee. De
`dominio/` salen solo las filas `| R-XXX-nn | Regla | Estado | Origen | Codigo |` (Codigo puede faltar),
sin identificador, con sufijos de objetivo o rol y sin el catalogo de eventos de auditoria (#790). Del resto, un fragmento por fila de tabla y otro por el texto de cada
seccion (## o ###); lo anterior al primer encabezado solo se carga en `planes-y-precios.md`.
El saneado esta en `markdown_sanitizer.py`; la puntuacion y el umbral, en `markdown_ranking.py`.
"""

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from src.assistant.domain.assistant import AssistantRole, KnowledgeSourcePort
from src.assistant.infrastructure.markdown_ranking import normalizar, ordenar
from src.assistant.infrastructure.markdown_sanitizer import sanear

SUFIJO_OBJETIVO = " (regla objetivo, aun no implementada)"
SUFIJO_ROL = " (accion exclusiva de gestor o administrador; no disponible para tu rol)"

ARCHIVOS_DOMINIO = (
    "dominio/acceso.md",
    "dominio/auditoria.md",
    "dominio/empresa.md",
    "dominio/membresia.md",
    "dominio/modulo.md",
    "dominio/tarifa.md",
    "dominio/turno.md",
)
ARCHIVOS_RAIZ = ("glosario.md", "planes-y-precios.md", "producto/mapa-de-pantallas.md", "producto/preguntas-frecuentes.md")
ARCHIVO_CON_PREAMBULO = "planes-y-precios.md"
ARCHIVO_MAPA = "mapa-de-pantallas.md"
ARCHIVO_FAQ = "preguntas-frecuentes.md"
# Ficheros cuyas secciones ## llevan restriccion por rol (RESTRICCIONES_MAPA).
ARCHIVOS_CON_RESTRICCION = (ARCHIVO_MAPA, ARCHIVO_FAQ)
# Secciones ## (titulo exacto del encabezado) que no llegan a ciertos roles (#621), en el mapa y en la FAQ. Sus ###
# y su texto propio heredan la restriccion. El administrador de plataforma ve todo.
RESTRICCIONES_MAPA: Mapping[str, frozenset[AssistantRole]] = {
    "Gestor (manager)": frozenset({AssistantRole.WORKER}),
    "Administrador de plataforma": frozenset({AssistantRole.WORKER, AssistantRole.MANAGER}),
}
# Columnas de tabla que describen el codigo, no el producto (encabezados normalizados).
COLUMNAS_OMITIDAS = frozenset({"nombre en codigo", "donde vive"})
ESTADO_RETIRADA = "retirada"
ESTADO_ABIERTO = "abierto"
MIN_ESPACIO_TRUNCADO = 8

# Fila de regla: la primera celda es un identificador R-XXX-nn (la cabecera no lo cumple).
RE_ID_REGLA = re.compile(r"^R-[A-Z]+-\d+$")
RE_ENCABEZADO = re.compile(r"^(#{2,3})\s+(.*\S)\s*$")
RE_SEPARADOR = re.compile(r"^\|?[\s:|-]*-[\s:|-]*\|?$")
RE_PA = re.compile(r"\bPA\b")
RE_CATALOGO_AUDITORIA = re.compile(r"^`[a-z0-9_]+\.[a-z0-9_]+`(:| y `)")


def _truncar(texto: str, limite: int) -> str:
    """Recorta el texto a `limite` caracteres como maximo; si recorta, termina en '...'."""
    if len(texto) <= limite:
        return texto
    if limite <= 3:
        return texto[:limite]
    return texto[: limite - 3] + "..."


def _ensamblar(base: str, sufijos: str, limite: int) -> str:
    """Une el texto base y sus sufijos sin pasar del limite, conservando los sufijos si es posible."""
    if len(base) + len(sufijos) <= limite:
        return base + sufijos
    espacio = limite - len(sufijos)
    if espacio >= MIN_ESPACIO_TRUNCADO:
        return _truncar(base, espacio) + sufijos
    return _truncar(base + sufijos, limite)


@dataclass(frozen=True)
class _Fragmento:
    """Fragmento indexado. `texto` no incluye sufijos; `busqueda` es su version normalizada."""

    texto: str
    busqueda: str
    titulo: str = ""
    es_regla: bool = False
    objetivo: bool = False
    menciona_manager: bool = False
    menciona_pa: bool = False
    menciona_worker: bool = False
    # Roles a los que no se devuelve el fragmento (secciones restringidas del mapa y de la FAQ, #621, #620).
    excluidos: frozenset[AssistantRole] = frozenset()


class MarkdownKnowledgeSource(KnowledgeSourcePort):
    """Busca fragmentos relevantes en los markdown de `docs_dir`. Carga y parsea una sola vez."""

    def __init__(
        self,
        docs_dir: Path,
        max_fragments: int = 4,
        max_fragment_chars: int = 1200,
        max_total_chars: int = 3000,
    ) -> None:
        self.docs_dir = docs_dir
        self._max_fragments = max_fragments
        self._max_fragment_chars = max_fragment_chars
        self._max_total_chars = max_total_chars
        self._fragmentos: list[_Fragmento] | None = None

    def find_relevant(
        self, question: str, role: AssistantRole, previous_questions: Sequence[str] = ()
    ) -> list[str]:
        visibles = [fragmento for fragmento in self._cargar() if role not in fragmento.excluidos]
        textos = [
            _mostrar(fragmento, role, self._max_fragment_chars)
            for fragmento in ordenar(visibles, question, previous_questions)
        ]
        return self._limitar(textos)

    def _limitar(self, textos: list[str]) -> list[str]:
        """Aplica max_fragments y max_total_chars sobre los textos ya ordenados.

        Un fragmento entero se incluye si cabe en el presupuesto restante. Solo el primero se trunca si
        por si solo excede el total; los siguientes que no caben se descartan.
        """
        resultado: list[str] = []
        total = 0
        for texto in textos:
            if len(resultado) >= self._max_fragments:
                break
            restante = self._max_total_chars - total
            if len(texto) <= restante:
                resultado.append(texto)
                total += len(texto)
            elif not resultado and restante > 0:
                resultado.append(_truncar(texto, restante))
                break
            else:
                break
        return resultado

    def _cargar(self) -> list[_Fragmento]:
        if self._fragmentos is None:
            fragmentos: list[_Fragmento] = []
            for ruta in self._rutas_permitidas():
                try:
                    contenido = ruta.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                if ruta.parent.name == "dominio":
                    fragmentos.extend(_parsear_reglas(contenido))
                else:
                    restricciones = RESTRICCIONES_MAPA if ruta.name in ARCHIVOS_CON_RESTRICCION else {}
                    fragmentos.extend(_parsear_secciones(contenido, ruta.name == ARCHIVO_CON_PREAMBULO, restricciones))
            self._fragmentos = fragmentos
        return self._fragmentos

    def _rutas_permitidas(self) -> list[Path]:
        """Lista cerrada de ficheros. Un symlink se acepta solo si apunta a uno de los ficheros regulares
        de la lista, de modo que nunca se lee nada fuera de ella, ni siquiera dentro de docs_dir."""
        candidatos = [self.docs_dir / nombre for nombre in (*ARCHIVOS_DOMINIO, *ARCHIVOS_RAIZ)]
        # Las subcarpetas (dominio/, producto/) no pueden ser symlinks; docs_dir si.
        candidatos = [
            ruta
            for ruta in candidatos
            if ruta.is_file() and (ruta.parent == self.docs_dir or not ruta.parent.is_symlink())
        ]
        reales_regulares = {ruta.resolve() for ruta in candidatos if not ruta.is_symlink()}
        return [ruta for ruta in candidatos if not ruta.is_symlink() or ruta.resolve() in reales_regulares]


def _mostrar(fragmento: _Fragmento, role: AssistantRole, limite: int) -> str:
    """Texto final del fragmento para el rol: el sufijo de rol precede al de objetivo."""
    sufijos = _sufijo_rol(fragmento, role) + (SUFIJO_OBJETIVO if fragmento.objetivo else "")
    return _ensamblar(fragmento.texto, sufijos, limite)


def _sufijo_rol(fragmento: _Fragmento, role: AssistantRole) -> str:
    """Advertencia para el worker o el manager si la regla describe una accion de gestor o de PA."""
    if not fragmento.es_regla:
        return ""
    if role == AssistantRole.WORKER:
        if (fragmento.menciona_manager or fragmento.menciona_pa) and not fragmento.menciona_worker:
            return SUFIJO_ROL
    elif role == AssistantRole.MANAGER:
        if fragmento.menciona_pa and not fragmento.menciona_manager and not fragmento.menciona_worker:
            return SUFIJO_ROL
    return ""


def _celdas(linea: str) -> list[str]:
    return [celda.strip() for celda in linea.strip("|").split("|")]


def _parsear_reglas(contenido: str) -> list[_Fragmento]:
    """Fragmentos de un fichero de dominio: solo sus filas de regla no retiradas."""
    fragmentos: list[_Fragmento] = []
    for linea in contenido.splitlines():
        limpia = linea.strip()
        if not limpia.startswith("|"):
            continue
        celdas = _celdas(limpia)
        if len(celdas) < 4 or not RE_ID_REGLA.match(celdas[0]):
            continue
        if celdas[2].casefold() == ESTADO_RETIRADA or RE_CATALOGO_AUDITORIA.match(celdas[1]):
            continue
        texto = sanear(celdas[1])
        if texto:
            fragmentos.append(_fragmento_regla(celdas, texto))
    return fragmentos


def _parsear_secciones(contenido: str, con_preambulo: bool, restricciones: Mapping) -> list[_Fragmento]:
    """Un fragmento por fila de tabla y otro con el texto de cada seccion (## o ###).

    `restricciones` indica, por titulo de seccion ##, los roles excluidos; un ### hereda el de su ## padre.
    """
    fragmentos: list[_Fragmento] = []
    titulo = ""
    texto_seccion: list[str] = []
    cabecera: list[str] = []
    cargar = con_preambulo
    excluidos: frozenset[AssistantRole] = frozenset()

    def anadir(cuerpo: str) -> None:
        if cuerpo:
            base = f"{titulo}: {cuerpo}" if titulo else cuerpo
            fragmentos.append(_fragmento_texto(base, titulo, excluidos))

    def cerrar_seccion() -> None:
        anadir(sanear(" ".join(texto_seccion)))
        texto_seccion.clear()

    for linea in contenido.splitlines():
        limpia = linea.strip()
        encabezado = RE_ENCABEZADO.match(linea)
        if encabezado:
            cerrar_seccion()
            titulo = sanear(encabezado.group(2))
            if len(encabezado.group(1)) == 2:
                excluidos = restricciones.get(encabezado.group(2), frozenset())
            cabecera = []
            cargar = True
        elif not cargar or not limpia:
            continue
        elif not limpia.startswith("|"):
            cabecera = []
            texto_seccion.append(limpia)
        elif not cabecera:
            cabecera = _celdas(limpia)
        elif not RE_SEPARADOR.match(limpia):
            anadir(_texto_fila(cabecera, _celdas(limpia)))
    cerrar_seccion()
    return fragmentos


def _texto_fila(cabecera: list[str], celdas: list[str]) -> str:
    """"h0: c0; h1: c1" sin las columnas tecnicas. Vacio si la primera celda no sobrevive al saneado."""
    partes: list[str] = []
    for indice, (columna, celda) in enumerate(zip(cabecera, celdas, strict=False)):
        if normalizar(columna) in COLUMNAS_OMITIDAS:
            continue
        valor = sanear(celda)
        if not valor:
            if indice == 0:
                return ""
            continue
        nombre = sanear(columna)
        partes.append(f"{nombre}: {valor}" if nombre else valor)
    return "; ".join(partes)


def _fragmento_regla(celdas: list[str], texto: str) -> _Fragmento:
    """`texto` es la regla saneada; las marcas de rol y objetivo salen del texto original."""
    regla, estado = celdas[1], celdas[2]
    codigo = celdas[4] if len(celdas) > 4 else ""
    normal = normalizar(regla)
    return _Fragmento(
        texto=texto,
        busqueda=normalizar(texto),
        es_regla=True,
        objetivo="objetivo" in codigo.casefold() or estado.casefold() == ESTADO_ABIERTO,
        menciona_manager="manager" in normal,
        menciona_pa=bool(RE_PA.search(regla)) or "administrador de plataforma" in normal or "/admin/" in normal,
        menciona_worker="worker" in normal,
    )


def _fragmento_texto(texto: str, titulo: str = "", excluidos: frozenset[AssistantRole] = frozenset()) -> _Fragmento:
    return _Fragmento(texto=texto, busqueda=normalizar(texto), titulo=normalizar(titulo), excluidos=excluidos)


def build_knowledge_source(env: Mapping[str, str] | None = None) -> KnowledgeSourcePort:
    """Construye la fuente desde `ASSISTANT_DOCS_DIR` (por defecto `<backend>/knowledge`).

    Si el directorio no existe, la fuente responde con una lista vacia (no hay error).
    """
    valores = os.environ if env is None else env
    configurado = valores.get("ASSISTANT_DOCS_DIR", "").strip()
    docs_dir = Path(configurado) if configurado else Path(__file__).resolve().parents[3] / "knowledge"
    return MarkdownKnowledgeSource(docs_dir)
