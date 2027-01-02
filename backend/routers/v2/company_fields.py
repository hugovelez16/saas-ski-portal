"""Campos de empresa compartidos por los esquemas de entrada y salida de la API v2 (#235).

Se extraen de los antiguos schemas.py de v1 sin cambios de comportamiento.
"""

import json
import unicodedata
from typing import Any

from contracts import MEMBER_SETTINGS_ALLOWED_KEYS, CompanySettings, PlatformSettings
from src.shared.domain.control_chars import has_control_chars

COMPANY_NAME_MAX = 120


def normalize_company_name(v: str | None) -> str:
    """Quita los espacios sobrantes, exige entre 1 y COMPANY_NAME_MAX caracteres y rechaza caracteres no validos.

    Los caracteres de categoria Unicode "Cc" (controles, p. ej. tabuladores o saltos de linea
    incrustados) se rechazan. Los surrogates sueltos (categoria "Cs", p. ej. un escape JSON
    "\\ud800" que no forma par) tambien se rechazan: no se pueden codificar a UTF-8 y provocarian
    un error 500 al guardar. Los de categoria "Cf" (p. ej. U+200D de las secuencias de emojis)
    se admiten.
    """
    if v is None:
        raise ValueError("El nombre de la empresa es obligatorio")
    name = v.strip()
    if not 1 <= len(name) <= COMPANY_NAME_MAX:
        raise ValueError(f"El nombre debe tener entre 1 y {COMPANY_NAME_MAX} caracteres")
    if any(unicodedata.category(c) == "Cs" for c in name):
        raise ValueError("El nombre no admite caracteres no validos")
    if has_control_chars(name):
        raise ValueError("El nombre no admite caracteres de control")
    return name


# Tope del JSON de `settings` y `worklog_definitions`: cada edicion se copia entera a la auditoria.
COMPANY_JSON_MAX_BYTES = 65536


def limit_company_json(v: dict[str, Any] | None) -> dict[str, Any] | None:
    if v is not None and len(json.dumps(v, default=str).encode("utf-8")) > COMPANY_JSON_MAX_BYTES:
        raise ValueError(f"El contenido supera el maximo de {COMPANY_JSON_MAX_BYTES} bytes")
    return v


def read_company_settings(raw: Any) -> dict[str, Any]:
    """Settings de empresa para respuestas: lectura tolerante con defaults aplicados."""
    source = raw if isinstance(raw, dict) else {}
    member_part = {key: value for key, value in source.items() if key in MEMBER_SETTINGS_ALLOWED_KEYS}
    company_part = {
        key: value
        for key, value in source.items()
        if key not in MEMBER_SETTINGS_ALLOWED_KEYS and key != "_platform"
    }
    return {**CompanySettings.from_db(company_part).model_dump(mode="json"), **member_part}


def read_company_platform_settings(raw: Any) -> dict[str, Any]:
    """Ajustes de plataforma para respuestas del PA: lectura tolerante con defaults aplicados."""
    source = raw if isinstance(raw, dict) else {}
    return PlatformSettings.from_db(source).model_dump(mode="json")
