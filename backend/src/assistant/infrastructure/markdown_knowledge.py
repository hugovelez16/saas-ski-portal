"""Fuente de conocimiento del asistente a partir de los markdown de `knowledge/` (#252).

Lista cerrada: `dominio/*.md` (solo hijos directos), `glosario.md`, `planes-y-precios.md` y
`producto/mapa-de-pantallas.md` (#328), relativos a `docs_dir`. Nada mas se lee. Las filas `| R-XXX-nn | Regla | Estado | Origen | Codigo |` se devuelven como
`[ID] texto`, con sufijos que marcan la regla como objetivo o como accion de gestor/PA para el rol del
asistente. El resto del contenido se devuelve por seccion de encabezado (## o ###).
"""

import math
import os
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from src.assistant.domain.assistant import AssistantRole, KnowledgeSourcePort

SUFIJO_OBJETIVO = " (regla objetivo, aun no implementada)"
SUFIJO_ROL = " (accion exclusiva de gestor o administrador; no disponible para tu rol)"

ARCHIVOS_RAIZ = ("glosario.md", "planes-y-precios.md", "producto/mapa-de-pantallas.md")
ESTADO_RETIRADA = "retirada"
ESTADO_ABIERTO = "abierto"
MIN_LETRAS_PALABRA = 4
MIN_ESPACIO_TRUNCADO = 8
RAIZ_LETRAS = 4
TOPE_APARICIONES = 2
PUNTOS_TITULO = 2
STOPWORDS = frozenset(
    "para como pero esta este estos estas esto eso esa ese sobre entre desde hasta cuando donde "
    "porque tambien todo toda todos todas otro otra otros otras tiene tengo puede pueden hacer algo "
    "quien cual cuales estan hay fue ser son las los del una unos unas que con por muy mas sus".split()
)

# Fila de regla: la primera celda es un identificador R-XXX-nn (la cabecera no lo cumple).
RE_ID_REGLA = re.compile(r"^R-[A-Z]+-\d+$")
RE_ENCABEZADO = re.compile(r"^(#{2,3})\s+(.*\S)\s*$")
RE_SEPARADOR = re.compile(r"^\|?[\s:|-]*-[\s:|-]*\|?$")
RE_PA = re.compile(r"\bPA\b")
RE_PALABRA = re.compile(r"[a-z]+")


def _normalizar(texto: str) -> str:
    """Minusculas, sin tildes, para comparar y puntuar."""
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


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


class MarkdownKnowledgeSource(KnowledgeSourcePort):
    """Busca fragmentos relevantes en los markdown de `docs_dir`. Carga y parsea una sola vez."""

    def __init__(
        self,
        docs_dir: Path,
        max_fragments: int = 5,
        max_fragment_chars: int = 800,
        max_total_chars: int = 3000,
    ) -> None:
        self.docs_dir = docs_dir
        self._max_fragments = max_fragments
        self._max_fragment_chars = max_fragment_chars
        self._max_total_chars = max_total_chars
        self._fragmentos: list[_Fragmento] | None = None

    def find_relevant(self, question: str, role: AssistantRole) -> list[str]:
        palabras = _palabras_utiles(question)
        if not palabras:
            return []
        fragmentos = self._cargar()
        pesos = _pesos(palabras, fragmentos)
        puntuados = []
        for orden, fragmento in enumerate(fragmentos):
            puntuacion = _puntuar(fragmento, palabras, pesos)
            if puntuacion > 0:
                puntuados.append((-puntuacion, orden, fragmento))
        puntuados.sort(key=lambda item: (item[0], item[1]))
        textos = [_mostrar(fragmento, role, self._max_fragment_chars) for _, _, fragmento in puntuados]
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
                fragmentos.extend(_parsear(contenido))
            self._fragmentos = fragmentos
        return self._fragmentos

    def _rutas_permitidas(self) -> list[Path]:
        """Lista cerrada de ficheros. Un symlink se acepta solo si apunta a uno de los ficheros regulares
        de la lista, de modo que nunca se lee nada fuera de ella, ni siquiera dentro de docs_dir."""
        candidatos = []
        dominio = self.docs_dir / "dominio"
        if dominio.is_dir() and not dominio.is_symlink():
            candidatos.extend(sorted(p for p in dominio.glob("*.md") if p.is_file()))
        candidatos.extend(self.docs_dir / nombre for nombre in ARCHIVOS_RAIZ)
        candidatos = [ruta for ruta in candidatos if ruta.is_file()]
        reales_regulares = {ruta.resolve() for ruta in candidatos if not ruta.is_symlink()}
        return [ruta for ruta in candidatos if not ruta.is_symlink() or ruta.resolve() in reales_regulares]


def _raiz(palabra: str) -> str:
    """Raiz aproximada para que "invito" encuentre "invitaciones" y "suspendo" encuentre "suspension"."""
    return palabra[:RAIZ_LETRAS] if len(palabra) > RAIZ_LETRAS else palabra


def _puntuar(fragmento: _Fragmento, palabras: list[str], pesos: dict[str, float]) -> float:
    """Apariciones de cada palabra (con tope) por su peso, y un extra si esta en el titulo de la seccion.

    Sin tope ni peso, las tablas largas del glosario y los casos limite ganaban a las secciones cortas del
    mapa (#429). El peso baja para las palabras que aparecen en muchos fragmentos ("turno", "empresa").
    """
    puntos = 0.0
    for palabra in palabras:
        raiz = _raiz(palabra)
        apariciones = fragmento.busqueda.count(raiz)
        if apariciones:
            extra = PUNTOS_TITULO if raiz in fragmento.titulo else 0
            puntos += (min(apariciones, TOPE_APARICIONES) + extra) * pesos[palabra]
    return puntos


def _pesos(palabras: list[str], fragmentos: list[_Fragmento]) -> dict[str, float]:
    """Peso tipo IDF: log(1 + total / fragmentos que contienen la palabra)."""
    total = len(fragmentos)
    pesos = {}
    for palabra in palabras:
        raiz = _raiz(palabra)
        con_palabra = sum(1 for fragmento in fragmentos if raiz in fragmento.busqueda)
        pesos[palabra] = math.log(1 + total / con_palabra) if con_palabra else 0.0
    return pesos


def _palabras_utiles(pregunta: str) -> list[str]:
    """Palabras de al menos 4 letras, sin tildes ni stopwords, sin repetir."""
    vistas: list[str] = []
    for palabra in RE_PALABRA.findall(_normalizar(pregunta)):
        if len(palabra) >= MIN_LETRAS_PALABRA and palabra not in STOPWORDS and palabra not in vistas:
            vistas.append(palabra)
    return vistas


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


def _parsear(contenido: str) -> list[_Fragmento]:
    """Convierte un markdown en fragmentos: filas de regla y un fragmento por seccion con texto."""
    fragmentos: list[_Fragmento] = []
    titulo = ""
    texto_seccion: list[str] = []

    def cerrar_seccion() -> None:
        cuerpo = " ".join(texto_seccion)
        if cuerpo:
            base = f"{titulo}: {cuerpo}" if titulo else cuerpo
            fragmentos.append(_fragmento_texto(base, titulo))
        texto_seccion.clear()

    for linea in contenido.splitlines():
        encabezado = RE_ENCABEZADO.match(linea)
        if encabezado:
            cerrar_seccion()
            titulo = encabezado.group(2).strip()
            continue
        limpia = linea.strip()
        if not limpia:
            continue
        if limpia.startswith("|"):
            celdas = [celda.strip() for celda in limpia.strip("|").split("|")]
            if len(celdas) >= 5 and RE_ID_REGLA.match(celdas[0]):
                if celdas[2].casefold() == ESTADO_RETIRADA:
                    continue
                fragmentos.append(_fragmento_regla(celdas))
                continue
            if RE_SEPARADOR.match(limpia) or (celdas[:2] == ["ID", "Regla"]):
                continue
            texto_seccion.append(" | ".join(celda for celda in celdas if celda))
            continue
        texto_seccion.append(limpia)
    cerrar_seccion()
    return fragmentos


def _fragmento_regla(celdas: list[str]) -> _Fragmento:
    id_regla, regla, estado, _origen, codigo = celdas[0], celdas[1], celdas[2], celdas[3], celdas[4]
    texto = f"[{id_regla}] {regla}"
    normal = _normalizar(regla)
    return _Fragmento(
        texto=texto,
        busqueda=_normalizar(texto),
        es_regla=True,
        objetivo="objetivo" in codigo.casefold() or estado.casefold() == ESTADO_ABIERTO,
        menciona_manager="manager" in normal,
        menciona_pa=bool(RE_PA.search(regla)) or "administrador de plataforma" in normal or "/admin/" in normal,
        menciona_worker="worker" in normal,
    )


def _fragmento_texto(texto: str, titulo: str = "") -> _Fragmento:
    return _Fragmento(texto=texto, busqueda=_normalizar(texto), titulo=_normalizar(titulo))


def build_knowledge_source(env: Mapping[str, str] | None = None) -> KnowledgeSourcePort:
    """Construye la fuente desde `ASSISTANT_DOCS_DIR` (por defecto `<backend>/knowledge`).

    Si el directorio no existe, la fuente responde con una lista vacia (no hay error).
    """
    valores = os.environ if env is None else env
    configurado = valores.get("ASSISTANT_DOCS_DIR", "").strip()
    docs_dir = Path(configurado) if configurado else Path(__file__).resolve().parents[3] / "knowledge"
    return MarkdownKnowledgeSource(docs_dir)
