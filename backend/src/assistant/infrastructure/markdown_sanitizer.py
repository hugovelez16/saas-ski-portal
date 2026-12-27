"""Saneado del texto de la documentacion antes de enviarlo al asistente (#619). Funciones puras.

Quita identificadores de regla, codigos HTTP, endpoints de API y `per_unit`: primero los parentesis y
coletillas que los citan y despues las frases que aun los contienen, sin cortar dentro de comillas,
backticks ni parentesis. Las rutas de pantalla se conservan.
"""

import re

CODIGOS_HTTP = "20[0-4]|40[01345]|410|41[35]|422|429|50[023]"
# Cifras que son limites o importes, no codigos. No se aplica a 409, que nunca es un limite.
UNIDADES = r"€|(?:caracteres|filas|turnos|d[ií]as|miembros|elementos)\b"
RE_PROHIBIDO = re.compile(
    r"\bR-[A-Z<]"
    # Codigo HTTP: no forma parte de un decimal o millar, ni de un limite ("200 filas", "1 a 200").
    r"|(?<!\d)(?<!\d[.,])(?:409(?![.,]?\d)"
    rf"|(?<!\d\sa\s)(?:{CODIGOS_HTTP})(?![.,]?\d)(?!\s*(?:{UNIDADES})))"
    r"|\b(?:GET|POST|PUT|PATCH|DELETE)\s+`?/"
    r"|/api/|/v2/|/auth/|/admin/impersonate|/work-logs|/companies/\{"
    r"|per_unit"
)
# Referencia a una regla o familia: R-XXX-nn, R-XXX-* o R-XXX, con o sin backticks.
REFERENCIA = r"`?R-[A-Z]+(?:-(?:\d+|\*))?`?"
RE_COLETILLA = re.compile(
    rf",\s*seg[uú]n\s+{REFERENCIA}|\s+ver\s+{REFERENCIA}|\s+si\s+`per_unit`\s+es\s+true"
)
RE_PARENTESIS = re.compile(r"\s*\(([^()]*)\)")
RE_CITA = re.compile(r'"[^"]*"|`[^`]*`')
RE_MARCA = re.compile("\x00(\\d+)\x00")
# Fin de oracion: punto seguido de espacio, salvo el de "p. ej.".
RE_FIN_ORACION = re.compile(r"(?<=\.)(?<!\bp\.)(?<!\bej\.)\s+")
RE_FIN_CLAUSULA = re.compile(r"(?<=;)\s+")


def _proteger(texto: str) -> tuple[str, list[str]]:
    """Sustituye parentesis, comillas y backticks por marcas y quita los parentesis prohibidos."""
    guardados: list[str] = []

    def guardar(bloque: str) -> str:
        guardados.append(bloque)
        return f"\x00{len(guardados) - 1}\x00"

    def resolver(grupo: re.Match[str]) -> str:
        return "" if RE_PROHIBIDO.search(grupo.group(1)) else guardar(grupo.group(0))

    cambios = 1
    while cambios:
        texto, cambios = RE_PARENTESIS.subn(resolver, texto)
    return RE_CITA.sub(lambda cita: guardar(cita.group(0)), texto), guardados


def _restaurar(texto: str, guardados: list[str]) -> str:
    while RE_MARCA.search(texto):
        texto = RE_MARCA.sub(lambda marca: guardados[int(marca.group(1))], texto)
    return texto


def _filtrar_oracion(oracion: str, guardados: list[str]) -> str:
    """Clausulas (separadas por ";") sin contenido prohibido. Sin la primera, las demas quedarian a
    media frase, asi que se descarta la oracion entera."""
    clausulas = [_restaurar(clausula, guardados) for clausula in RE_FIN_CLAUSULA.split(oracion)]
    utiles = [clausula for clausula in clausulas if not RE_PROHIBIDO.search(clausula)]
    if len(utiles) == len(clausulas):
        return " ".join(utiles)
    if not utiles or utiles[0] != clausulas[0]:
        return ""
    return " ".join(utiles).rstrip(";.") + "."


def sanear(texto: str) -> str:
    """Texto sin contenido interno; cadena vacia si no queda ninguna frase util."""
    marcado, guardados = _proteger(RE_COLETILLA.sub("", texto))
    oraciones = (_filtrar_oracion(oracion, guardados) for oracion in RE_FIN_ORACION.split(marcado))
    return " ".join(oracion for oracion in oraciones if oracion).strip()
