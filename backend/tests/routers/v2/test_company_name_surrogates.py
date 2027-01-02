"""Nombres de empresa con surrogates Unicode sueltos en el cuerpo JSON (#658).

Un escape JSON como "\\ud800" es un surrogate suelto: Python lo acepta en str, pero no se puede
codificar a UTF-8. Si llega a `name`, la validacion debe responder 422 (no 500) y no debe tocar
la base de datos. Los pares surrogate validos (emojis escapados en JSON) si se aceptan.

El cuerpo se envia como bytes crudos porque el cliente HTTP no puede codificar el surrogate.
Se reutilizan los helpers de test_own_companies.py y el patron de autenticacion de test_v2_companies.py.
"""

import json
import uuid

from fastapi.testclient import TestClient

from tests.factories import as_user, make_user
from tests.routers.v2.test_own_companies import (
    COMPANIES,
    ME_COMPANIES,
    _company_row,
    _counts,
    _own,
    _pa_normal,
    worker_unico,  # noqa: F401 (fixture)
)

SURROGATE_NAME = "Escuela \ud800 Norte"
# Emoji compuesto (familia/ZWJ) y acento: U+200D es categoria Cf, no Cc, y debe admitirse.
EMOJI_ZWJ_NAME = "Escuela Pe\u00f1a \U0001f468\u200d\U0001f3eb"
# Par surrogate valido: el emoji viaja escapado en JSON como par ud83d/udc68.
ESCAPED_PAIR_JSON = '{"name": "Escuela \\ud83d\\udc68 Norte"}'
ESCAPED_PAIR_NAME = "Escuela \U0001f468 Norte"

JSON_HEADERS = {"Content-Type": "application/json"}


def _raw(client: TestClient, method: str, path: str, body: bytes):
    """Envia el cuerpo tal cual (bytes ASCII). Si el servidor fallara con 500, el TestClient relanza la excepcion."""
    return client.request(method, path, content=body, headers=JSON_HEADERS)


def _raw_json(payload: dict) -> bytes:
    # json.dumps con ensure_ascii (por defecto) escapa el surrogate como \ud800 en texto ASCII.
    return json.dumps(payload).encode("ascii")


def _locs(resp) -> list[tuple]:
    return [tuple(err["loc"]) for err in resp.json()["detail"]]


def _assert_422_en_name(resp):
    assert resp.status_code == 422, resp.text
    body = resp.json()
    assert isinstance(body["detail"], list) and body["detail"], body
    assert any("name" in loc for loc in _locs(resp)), body


# --- 1. POST /v2/me/companies (alta propia) ---


def test_alta_propia_con_surrogate_en_name_responde_422_sin_crear(client, db):
    # #658 (R-EMP-06): surrogate suelto en name en el alta propia -> 422 con loc name y sin efectos.
    as_user(client, make_user(db))
    before = _counts(db)

    resp = _raw(client, "POST", ME_COMPANIES, _raw_json({"name": SURROGATE_NAME}))

    _assert_422_en_name(resp)
    assert _counts(db) == before


# --- 2. PUT /v2/companies/{id}/name (renombrado por worker unico) ---


def test_renombrado_con_surrogate_en_name_responde_422_y_no_cambia_nada(client, db, worker_unico):  # noqa: F811
    # #658 (R-EMP-07): surrogate suelto en name al renombrar -> 422 con loc name; el nombre en BD no cambia.
    company = worker_unico.company
    old_name = company.name
    as_user(client, worker_unico.user, company)
    before = _counts(db)

    resp = _raw(client, "PUT", f"{COMPANIES}/{company.id}/name", _raw_json({"name": SURROGATE_NAME}))

    _assert_422_en_name(resp)
    assert _counts(db) == before
    assert _company_row(db, company.id).name == old_name


# --- 3. PUT /v2/companies/{id} (edicion PA, CompanyUpdateV2) ---


def test_edicion_pa_con_surrogate_en_name_responde_422_y_no_cambia_nada(client, db):
    # #658 (validacion de CompanyUpdateV2): surrogate suelto en name en la edicion del PA -> 422; BD sin cambios.
    company = _own(db, make_user(db))
    old_name = company.name
    _pa_normal(client, db)
    before = _counts(db)

    resp = _raw(client, "PUT", f"{COMPANIES}/{company.id}", _raw_json({"name": SURROGATE_NAME}))

    _assert_422_en_name(resp)
    assert _counts(db) == before
    assert _company_row(db, company.id).name == old_name


# --- 4. POST /v2/companies (alta PA, CompanyCreateV2) ---


def test_alta_pa_con_surrogate_en_name_responde_422_sin_crear(client, db):
    # #658 (validacion de CompanyCreateV2): surrogate suelto en name en el alta del PA -> 422 sin efectos.
    _pa_normal(client, db)
    before = _counts(db)

    resp = _raw(client, "POST", COMPANIES, _raw_json({"name": SURROGATE_NAME, "tax_config": {}}))

    _assert_422_en_name(resp)
    assert _counts(db) == before


# --- 5. Emojis con ZWJ y pares surrogate validos ---


def test_alta_propia_con_emoji_zwj_y_acentos_responde_201_intacto(client, db):
    # #658 (R-EMP-06): U+200D (Cf) y acentos se admiten; el nombre se guarda intacto.
    as_user(client, make_user(db))

    resp = _raw(client, "POST", ME_COMPANIES, _raw_json({"name": EMOJI_ZWJ_NAME}))

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == EMOJI_ZWJ_NAME
    assert _company_row(db, uuid.UUID(resp.json()["id"])).name == EMOJI_ZWJ_NAME


def test_renombrado_con_emoji_zwj_y_acentos_responde_200_intacto(client, db, worker_unico):  # noqa: F811
    # #658 (R-EMP-07): el renombrado acepta U+200D y acentos y guarda el nombre intacto.
    company = worker_unico.company
    as_user(client, worker_unico.user, company)

    resp = _raw(client, "PUT", f"{COMPANIES}/{company.id}/name", _raw_json({"name": EMOJI_ZWJ_NAME}))

    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == EMOJI_ZWJ_NAME
    assert _company_row(db, company.id).name == EMOJI_ZWJ_NAME


def test_par_surrogate_valido_escapado_en_json_se_acepta(client, db):
    # #658 (R-EMP-06): un emoji escapado como par surrogate valido (\ud83d\udc68) es texto valido y se guarda.
    as_user(client, make_user(db))

    resp = _raw(client, "POST", ME_COMPANIES, ESCAPED_PAIR_JSON.encode("ascii"))

    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == ESCAPED_PAIR_NAME
    assert _company_row(db, uuid.UUID(resp.json()["id"])).name == ESCAPED_PAIR_NAME
