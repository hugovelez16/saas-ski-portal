"""Puntuacion y umbral de los fragmentos de documentacion del asistente (#252, #618). Funciones puras.

Un fragmento solo se devuelve si cubre una parte suficiente de la pregunta: el peso de las palabras que
casa sobre el peso de todas, contando las que no estan en ningun fragmento con el peso maximo. Ese umbral
no depende del mejor resultado, asi una pregunta sin documento devuelve una lista vacia. Las preguntas
anteriores del usuario solo cuentan si la actual parece un seguimiento (casi todas sus palabras estan en
la documentacion) y pesan menos que ella.
"""

import math
import re
import unicodedata
from collections.abc import Sequence
from typing import Protocol, TypeVar

MIN_LETRAS_PALABRA = 4
RAIZ_LETRAS = 4
TOPE_APARICIONES = 2
PUNTOS_TITULO = 2
# Cobertura minima de la pregunta para devolver un fragmento.
MIN_COBERTURA = 0.35
# Si el fragmento casa una sola palabra de la pregunta, esta debe pesar mas que esto sobre el total.
MIN_COBERTURA_UNA_PALABRA = 0.4
# Parte del peso de la pregunta presente en la documentacion para tratarla como seguimiento.
MIN_CONOCIDO_SEGUIMIENTO = 0.75
PESO_HISTORIAL = 0.6
# Fraccion de la mejor puntuacion por debajo de la cual un fragmento se descarta.
FRACCION_DEL_MEJOR = 0.2
STOPWORDS = frozenset(
    "para como pero esta este estos estas esto eso esa ese sobre entre desde hasta cuando donde "
    "porque tambien todo toda todos todas otro otra otros otras tiene tengo puede pueden hacer algo "
    "quien cual cuales estan hay fue ser son las los del una unos unas que con por muy mas sus "
    "cuanto cuanta cuantos cuantas vale "
    # Relleno conversacional: casi no aparece en la documentacion y hundiria la cobertura.
    "quiero quieres queremos quisiera queria necesito necesitas necesitamos puedo puedes podemos podria "
    "saber sabes hago haces hace hacemos hecho creo crear crea creas poner pongo pone pones "
    "olvidado olvide olvidar alguien alguno alguna algunos algunas algun nadie nada "
    "hola gracias favor buenos buenas aplicacion".split()
)
RE_PALABRA = re.compile(r"[a-z]+")


class Indexado(Protocol):
    """Lo que la puntuacion necesita de un fragmento: texto y titulo ya normalizados."""

    busqueda: str
    titulo: str


F = TypeVar("F", bound=Indexado)


def normalizar(texto: str) -> str:
    """Minusculas, sin tildes, para comparar y puntuar."""
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def ordenar(fragmentos: Sequence[F], pregunta: str, preguntas_previas: Sequence[str] = ()) -> list[F]:
    """Fragmentos que superan el umbral, de mayor a menor puntuacion y, en empate, por orden de aparicion."""
    actuales = _palabras_utiles(pregunta)
    previas = [p for p in _palabras_utiles(" ".join(preguntas_previas)) if p not in actuales]
    if not fragmentos or not (actuales or previas):
        return []
    frecuencias = _frecuencias(actuales + previas, fragmentos)
    pesos = _pesos(frecuencias, len(fragmentos))
    peso_actual = sum(pesos[p] for p in actuales)
    # Con palabras que no estan en la documentacion es un cambio de tema y el historial no cuenta.
    # Sin palabras utiles ("y eso?") es un seguimiento.
    conocido = sum(pesos[p] for p in actuales if frecuencias[p])
    seguimiento = conocido >= MIN_CONOCIDO_SEGUIMIENTO * peso_actual
    previas = [p for p in previas if frecuencias[p]] if seguimiento else []
    peso_previo = sum(pesos[p] for p in previas)

    puntuados = []
    for orden, fragmento in enumerate(fragmentos):
        casadas = [p for p in actuales if _raiz(p) in fragmento.busqueda]
        cobertura = sum(pesos[p] for p in casadas) / peso_actual if casadas else 0.0
        if len(casadas) == 1 and cobertura <= MIN_COBERTURA_UNA_PALABRA:
            cobertura = 0.0
        # Casar una sola palabra puntua en proporcion a lo que pesa, para no adelantar a quien casa mas.
        factor = cobertura if len(casadas) == 1 else 1.0
        anteriores = [p for p in previas if _raiz(p) in fragmento.busqueda]
        if anteriores:
            cobertura = max(cobertura, sum(pesos[p] for p in anteriores) / peso_previo)
        if cobertura >= MIN_COBERTURA:
            puntuacion = factor * _puntuar(fragmento, actuales, pesos)
            puntuacion += PESO_HISTORIAL * _puntuar_historial(fragmento, anteriores, pesos)
            puntuados.append((-puntuacion, orden, fragmento))
    puntuados.sort(key=lambda item: (item[0], item[1]))
    minimo = -puntuados[0][0] * FRACCION_DEL_MEJOR if puntuados else 0.0
    return [fragmento for negativa, _, fragmento in puntuados if -negativa >= minimo]


def _raiz(palabra: str) -> str:
    """Raiz aproximada para que "invito" encuentre "invitaciones" y "suspendo" encuentre "suspension"."""
    return palabra[:RAIZ_LETRAS] if len(palabra) > RAIZ_LETRAS else palabra


def _puntuar(fragmento: Indexado, palabras: list[str], pesos: dict[str, float]) -> float:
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


def _puntuar_historial(fragmento: Indexado, palabras: list[str], pesos: dict[str, float]) -> float:
    """Puntos de la mejor palabra de preguntas anteriores, sin extra de titulo.

    Solo cuenta la mejor para que el contexto oriente la busqueda sin imponerse a la pregunta actual.
    """
    return max(
        (min(fragmento.busqueda.count(_raiz(p)), TOPE_APARICIONES) * pesos[p] for p in palabras),
        default=0.0,
    )


def _frecuencias(palabras: list[str], fragmentos: Sequence[Indexado]) -> dict[str, int]:
    """Numero de fragmentos que contienen cada palabra."""
    return {p: sum(1 for fragmento in fragmentos if _raiz(p) in fragmento.busqueda) for p in palabras}


def _pesos(frecuencias: dict[str, int], total: int) -> dict[str, float]:
    """Peso tipo IDF: log(1 + total / fragmentos que contienen la palabra). Si ninguno, el maximo."""
    return {palabra: math.log(1 + total / max(n, 1)) for palabra, n in frecuencias.items()}


def _palabras_utiles(pregunta: str) -> list[str]:
    """Palabras de al menos 4 letras, sin tildes ni stopwords, sin repetir."""
    vistas: list[str] = []
    for palabra in RE_PALABRA.findall(normalizar(pregunta)):
        if len(palabra) >= MIN_LETRAS_PALABRA and palabra not in STOPWORDS and palabra not in vistas:
            vistas.append(palabra)
    return vistas
