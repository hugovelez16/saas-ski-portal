"""Utilidades para detectar y eliminar caracteres de control Unicode (categoria "Cc") en textos de entrada.

Solo se consideran los de categoria "Cc" (p. ej. tabulador, salto de linea, NUL). Los de otras categorias,
como "Cf" (U+200D de las secuencias de emojis), se conservan.
"""

import unicodedata


def has_control_chars(value: str) -> bool:
    """Indica si el texto contiene algun caracter de control (categoria Unicode "Cc")."""
    return any(unicodedata.category(c) == "Cc" for c in value)


def strip_control_chars(value: str) -> str:
    """Elimina todos los caracteres de control (categoria Unicode "Cc") sin sustituirlos."""
    return "".join(c for c in value if unicodedata.category(c) != "Cc")
