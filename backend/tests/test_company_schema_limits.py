"""Limites de los schemas de escritura de empresa en la API v2.

- Tope de tamano del JSON de empresa (settings y worklog_definitions) en CompanyCreateV2 y CompanyUpdateV2.
- Nombre de empresa sin caracteres de control Unicode (categoria Cc) tras recortar los espacios de los extremos
  (#534). Cubre los cuatro endpoints de escritura de nombre: CompanyCreateV2 (POST /v2/companies),
  CompanyUpdateV2 (PUT /v2/companies/{id}), CompanyNameIn (POST /v2/me/companies y PUT /v2/companies/{id}/name).
"""

import unicodedata

import pytest
from pydantic import ValidationError
from routers.v2 import own_company_schemas
from routers.v2 import schemas as v2_schemas
from routers.v2.company_fields import COMPANY_JSON_MAX_BYTES


def _big():
    return {"k": "x" * (COMPANY_JSON_MAX_BYTES + 1)}


@pytest.mark.parametrize("field", ["settings", "platform_settings", "worklog_definitions"])
def test_update_rechaza_json_demasiado_grande(field):
    with pytest.raises(ValidationError):
        v2_schemas.CompanyUpdateV2(**{field: _big()})


@pytest.mark.parametrize("field", ["settings", "platform_settings", "worklog_definitions"])
def test_create_rechaza_json_demasiado_grande(field):
    with pytest.raises(ValidationError):
        v2_schemas.CompanyCreateV2(name="Empresa", tax_config={}, **{field: _big()})


def test_json_normal_se_acepta():
    update = v2_schemas.CompanyUpdateV2(
        settings={"default_is_gross": True},
        platform_settings={"modules": {"coordination": True}},
    )
    assert update.settings is not None
    assert update.settings.default_is_gross is True
    assert update.platform_settings is not None
    assert update.platform_settings.modules == {"coordination": True}


# --- Nombre de empresa: sin caracteres de control Cc (#534) ---


def _create_name(name):
    return v2_schemas.CompanyCreateV2(name=name, tax_config={})


def _update_name(name):
    return v2_schemas.CompanyUpdateV2(name=name)


def _name_in(name):
    return own_company_schemas.CompanyNameIn(name=name)


# Los cuatro endpoints de escritura de nombre (POST /v2/companies, PUT /v2/companies/{id},
# POST /v2/me/companies, PUT /v2/companies/{id}/name) validan con estos tres schemas.
ESQUEMAS_NOMBRE = [_create_name, _update_name, _name_in]
ESQUEMAS_IDS = ["create_v2", "update_v2", "name_in"]

# Caracteres Cc en el interior del nombre: no se recortan y deben rechazarse. Incluye NUL, CR, LF, tabulador,
# ESC, DEL y NEL (U+0085).
CONTROL_EN_MEDIO = ["\x00", "\r", "\n", "\t", "\x1b", "\x7f", "\x85"]


@pytest.mark.parametrize("esquema", ESQUEMAS_NOMBRE, ids=ESQUEMAS_IDS)
@pytest.mark.parametrize("caracter", CONTROL_EN_MEDIO, ids=[f"U+{ord(c):04X}" for c in CONTROL_EN_MEDIO])
def test_nombre_rechaza_control_en_medio(esquema, caracter):
    # #534 (R-EMP-01, R-EMP-06 y R-EMP-07): un caracter Cc en el interior del nombre da 422 en los cuatro endpoints.
    with pytest.raises(ValidationError):
        esquema(f"Escuela{caracter}Sierra")


@pytest.mark.parametrize("esquema", ESQUEMAS_NOMBRE, ids=ESQUEMAS_IDS)
@pytest.mark.parametrize(
    "nombre",
    ["\x00Escuela", "Escuela\x00", "\x1bEscuela", "Escuela\x1b", "\x7fEscuela", "\x7f", "\x00"],
    ids=["nul_inicio", "nul_final", "esc_inicio", "esc_final", "del_inicio", "solo_del", "solo_nul"],
)
def test_nombre_rechaza_control_en_extremo_que_no_es_espacio(esquema, nombre):
    # #534 (R-EMP-01, R-EMP-06 y R-EMP-07): NUL, ESC y DEL no son espacios: en los extremos tambien se rechazan.
    with pytest.raises(ValidationError):
        esquema(nombre)


@pytest.mark.parametrize("esquema", ESQUEMAS_NOMBRE, ids=ESQUEMAS_IDS)
@pytest.mark.parametrize(
    "nombre,esperado",
    [
        ("\tEscuela\t", "Escuela"),
        ("Escuela\n", "Escuela"),
        ("\rEscuela\r\n", "Escuela"),
        ("  Escuela  ", "Escuela"),
    ],
    ids=["tabulador_en_extremos", "lf_final", "cr_lf_en_extremos", "espacios"],
)
def test_nombre_recorta_blancos_de_los_extremos(esquema, nombre, esperado):
    # #534 (R-EMP-01, R-EMP-06 y R-EMP-07): los blancos de los extremos se siguen recortando como hoy (nombre valido tras el recorte).
    assert esquema(nombre).name == esperado


@pytest.mark.parametrize("esquema", ESQUEMAS_NOMBRE, ids=ESQUEMAS_IDS)
@pytest.mark.parametrize(
    "nombre",
    [
        "Escuela Sierra Ñandú",
        "Escuela de esquí Año Nuevo",
        "Escuela 🎿",
        "Escuela 👩\u200d🎿",
        "Escuela\u200dSierra",
    ],
    ids=["tildes_y_enes", "tildes_mayusculas", "emoji", "emoji_compuesto_zwj", "zwj_en_medio"],
)
def test_nombre_acepta_texto_valido(esquema, nombre):
    # #534 (R-EMP-01, R-EMP-06 y R-EMP-07): nombres validos con letras con tilde, enes, emojis y U+200D (categoria Cf, no Cc), que siguen permitidos.
    assert unicodedata.category("\u200d") == "Cf"
    assert esquema(nombre).name == nombre
