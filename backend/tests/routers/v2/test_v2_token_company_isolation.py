"""Aislamiento por claim `cid`: un miembro de la empresa A con token de la empresa B no accede a B (#235).

Un usuario que no es miembro activo de B no puede usar el token con `cid` = B para leer ni escribir en B,
aunque sea miembro de A. El `cid` del token se fija con `as_user` (mismo mecanismo que el resto de tests v2).
"""

import pytest

from tests.factories import as_user, make_company, make_member, make_user

BASE = "/v2/companies"
MSG_NO_ACCESS = "No tienes acceso a esta empresa"


@pytest.fixture
def scenario(db):
    company_a = make_company(db, name="Escuela Alfa")
    company_b = make_company(db, name="Escuela Beta")
    return company_a, company_b


# R-ACC-79, R-ACC-33, R-ACC-41: la membresia de la empresa activa (`cid`) se valida contra BD en cada peticion;
# sin membresia en B, 403 sea cual sea el rol en A.
@pytest.mark.parametrize("role", ["manager", "worker"])
def test_member_of_a_with_token_of_b_cannot_read_b(client, db, scenario, role):
    company_a, company_b = scenario
    user = make_user(db)
    make_member(db, user, company_a, role=role)
    as_user(client, user, company_b)

    resp = client.get(f"{BASE}/{company_b.id}")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == MSG_NO_ACCESS
    assert "Escuela Beta" not in resp.text


# R-ACC-33, R-ACC-41: la escritura tambien se bloquea con el token de B; la empresa B no cambia.
def test_member_of_a_with_token_of_b_cannot_write_settings_of_b(client, db, scenario):
    company_a, company_b = scenario
    user = make_user(db)
    make_member(db, user, company_a, role="manager")
    as_user(client, user, company_b)
    settings_before = dict(company_b.settings or {})

    resp = client.put(f"{BASE}/{company_b.id}/settings", json={"settings": {"default_is_gross": True}})

    assert resp.status_code == 403, resp.text
    db.refresh(company_b)
    assert dict(company_b.settings or {}) == settings_before


# R-ACC-33: control positivo del mismo escenario con el token de A; prueba que el 403 anterior es por el cid.
def test_member_of_a_with_token_of_a_reads_a(client, db, scenario):
    company_a, _ = scenario
    user = make_user(db)
    make_member(db, user, company_a, role="manager")
    as_user(client, user, company_a)

    resp = client.get(f"{BASE}/{company_a.id}")

    assert resp.status_code == 200, resp.text
    assert resp.json()["id"] == str(company_a.id)
