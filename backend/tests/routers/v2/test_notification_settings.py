"""Ajustes de avisos de turno por empresa (issue #97, F2 push) en la API v2 y reglas de plantillas.

Rutas: GET y PUT /v2/companies/{company_id}/notification-settings.

Reglas: #97 (criterio 6: lectura y escritura para manager y PA, worker 403, manager de otra empresa 403/404,
"ver como" 403, cada cambio deja fila en audit_logs; criterio 5: plantillas por kind renderizadas, 422 con
variable fuera de lista o con importes), R-AUD-01 (auditoria de cada cambio), R-ACC-47 (en "ver como" no hay
escritura), ADR-0004 (aislamiento multiempresa), ADR-0008 (cuerpos y respuestas en snake_case).

Las pruebas de plantillas del dominio (validate_templates, render_template) son puras y no usan BD.
"""

import models
import pytest
from src.push.domain.notification_policy import (
    ALLOWED_TEMPLATE_VARIABLES,
    DEFAULT_TEMPLATES,
    render_template,
    validate_templates,
)
from src.shared.domain.domain_exceptions import ValidationDomainException

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
VIEW_AS_MANAGER = {"view_as": "manager"}
AUDIT_ACTION = "notification_settings.updated"
KINDS = ("work_log_assigned", "work_log_changed", "work_log_cancelled")


def _base(company_id) -> str:
    return f"/v2/companies/{company_id}/notification-settings"


def _templates(title: str = "Nuevo turno en {empresa}", body: str = "{tipo} del {fecha_inicio} al {fecha_fin}") -> dict:
    return {kind: {"title": title, "body": body} for kind in KINDS}


def _payload(**overrides) -> dict:
    payload = {"mode": "automatico", "email_fallback": True, "templates": _templates()}
    payload.update(overrides)
    return payload


def _audit_rows(db, company_id):
    db.expire_all()
    return (
        db.query(models.AuditLog)
        .filter(models.AuditLog.action == AUDIT_ACTION, models.AuditLog.company_id == company_id)
        .all()
    )


@pytest.fixture
def world(db):
    """Empresa con manager y worker, empresa ajena con su manager y un PA que no es miembro."""
    company = make_company(db, name="Escuela Norte")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    pa = make_user(db, role="admin")

    other = make_company(db, name="Escuela Sur")
    other_manager = make_user(db)
    make_member(db, other_manager, other, role="manager")

    return {
        "company": company,
        "manager": manager,
        "worker": worker,
        "pa": pa,
        "other": other,
        "other_manager": other_manager,
    }


# --- Lectura ---


def test_pa_lee_la_configuracion_por_defecto_sin_fila(client, world):
    """#97 (6): sin fila de ajustes el PA recibe el modo manual, sin email de respaldo y las plantillas por defecto."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mode"] == "manual"
    assert body["email_fallback"] is False
    assert set(body["templates"]) == set(KINDS)
    for kind in KINDS:
        assert set(body["templates"][kind]) == {"title", "body"}
    assert "updated_at" in body


def test_manager_lee_la_configuracion_de_su_empresa(client, world):
    """#97 (6): el manager de la empresa puede leer los ajustes."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    assert resp.json()["mode"] == "manual"


# --- Escritura ---


def test_manager_guarda_y_la_lectura_devuelve_lo_guardado(client, db, world):
    """#97 (6): el manager guarda modo, email de respaldo y plantillas; el GET posterior devuelve lo guardado."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    put = client.put(_base(company.id), json=_payload())

    assert put.status_code == 200, put.text
    assert put.json()["mode"] == "automatico"
    assert put.json()["email_fallback"] is True
    get = client.get(_base(company.id))
    assert get.status_code == 200, get.text
    assert get.json()["mode"] == "automatico"
    assert get.json()["templates"]["work_log_assigned"]["title"] == "Nuevo turno en {empresa}"


def test_pa_guarda_la_configuracion(client, world):
    """#97 (6): el PA puede escribir los ajustes de cualquier empresa."""
    company = world["company"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.put(_base(company.id), json=_payload(mode="manual", email_fallback=False))

    assert resp.status_code == 200, resp.text
    assert resp.json()["mode"] == "manual"


def test_cada_cambio_deja_una_fila_de_auditoria(client, db, world):
    """#97 (6) / R-AUD-01: cada PUT deja una fila notification_settings.updated de la empresa."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    assert client.put(_base(company.id), json=_payload(mode="manual")).status_code == 200
    assert client.put(_base(company.id), json=_payload(mode="automatico")).status_code == 200

    rows = _audit_rows(db, company.id)
    assert len(rows) == 2


# --- Autorizacion ---


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_worker_recibe_403(client, db, world, method):
    """#97 (6): el worker no lee ni escribe los ajustes de avisos (403) y no queda auditoria."""
    company = world["company"]
    as_user(client, world["worker"], company, claims={"role": "worker"})

    if method == "get":
        resp = client.get(_base(company.id))
    else:
        resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code == 403, resp.text
    assert _audit_rows(db, company.id) == []


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_manager_de_otra_empresa_recibe_403_o_404(client, db, world, method):
    """#97 (6) / ADR-0004: el manager de la empresa Sur no accede a los ajustes de la empresa Norte."""
    company = world["company"]
    as_user(client, world["other_manager"], world["other"], claims={"role": "manager"})

    if method == "get":
        resp = client.get(_base(company.id))
    else:
        resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code in (403, 404), resp.text
    assert _audit_rows(db, company.id) == []


@pytest.mark.parametrize("method", ["get", "put"], ids=["get", "put"])
def test_ver_como_recibe_403(client, db, world, method):
    """#97 (6) / R-ACC-47: en modo "ver como" el PA no lee ni escribe los ajustes (403)."""
    company = world["company"]
    as_user(client, world["pa"], company, claims=VIEW_AS_MANAGER)

    if method == "get":
        resp = client.get(_base(company.id))
    else:
        resp = client.put(_base(company.id), json=_payload())

    assert resp.status_code == 403, resp.text
    assert _audit_rows(db, company.id) == []


def test_sin_autenticacion_recibe_401(client, world):
    """#97: sin token la lectura responde 401."""
    client.cookies.clear()

    resp = client.get(_base(world["company"].id))

    assert resp.status_code == 401, resp.text


# --- Validacion (422) ---


@pytest.mark.parametrize(
    "body_text",
    [
        "Turno de {saldo}",
        "Hola {nombre_alumno}",
    ],
    ids=["variable_saldo", "variable_nombre"],
)
def test_variable_fuera_de_lista_responde_422_y_no_guarda(client, db, world, body_text):
    """#97 (5): una variable que no esta en ALLOWED_TEMPLATE_VARIABLES responde 422 y no cambia nada."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    resp = client.put(_base(company.id), json=_payload(templates=_templates(body=body_text)))

    assert resp.status_code == 422, resp.text
    assert _audit_rows(db, company.id) == []


@pytest.mark.parametrize(
    "text",
    ["Tu turno cuesta 45 €", "Importe: 40,50 EUR", "Pagas 12.00 euros", "Tarifa del turno"],
    ids=["simbolo-euro", "decimal-eur", "euros", "palabra-tarifa"],
)
def test_plantilla_con_importes_responde_422(client, world, text):
    """#97 (5): plantillas con cifras y simbolo de moneda, o con las palabras importe/tarifa/euros, responden 422."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    resp = client.put(_base(company.id), json=_payload(templates=_templates(body=text)))

    assert resp.status_code == 422, resp.text


def test_modo_fuera_de_lista_responde_422(client, world):
    """#97 (6): mode debe ser automatico o manual."""
    company = world["company"]
    as_user(client, world["manager"], company, claims={"role": "manager"})

    resp = client.put(_base(company.id), json=_payload(mode="semanal"))

    assert resp.status_code == 422, resp.text


# --- Dominio: plantillas (5) ---


def test_plantillas_por_defecto_cubren_los_tres_kinds_y_usan_solo_variables_permitidas():
    """#97 (5): hay plantilla por defecto para cada kind y solo usa variables de la lista."""
    assert set(DEFAULT_TEMPLATES) == set(KINDS)
    for kind in KINDS:
        validate_templates({kind: DEFAULT_TEMPLATES[kind]})


def test_render_sustituye_las_cuatro_variables_permitidas():
    """#97 (5): render_template sustituye empresa, tipo, fecha_inicio y fecha_fin."""
    values = {
        "empresa": "Escuela Norte",
        "tipo": "particular",
        "fecha_inicio": "2026-01-10",
        "fecha_fin": "2026-01-11",
    }

    rendered = render_template("{empresa}: {tipo} {fecha_inicio}-{fecha_fin}", values)

    assert rendered == "Escuela Norte: particular 2026-01-10-2026-01-11"


def test_variables_permitidas_son_exactamente_las_del_contrato():
    """#97 (5): la lista de variables es la del contrato, sin campos de persona ni de importe."""
    assert set(ALLOWED_TEMPLATE_VARIABLES) == {"empresa", "tipo", "fecha_inicio", "fecha_fin"}


def test_validate_templates_acepta_variables_permitidas():
    """#97 (5): una plantilla con las variables permitidas y sin cifras es valida."""
    validate_templates(_templates(title="Turno en {empresa}", body="{tipo} {fecha_inicio} {fecha_fin}"))


def test_validate_templates_rechaza_variable_fuera_de_lista():
    """#97 (5): una variable fuera de la lista lanza ValidationDomainException (422 en HTTP)."""
    with pytest.raises(ValidationDomainException):
        validate_templates(_templates(body="{tarifa_hora}"))


def test_validate_templates_rechaza_importes():
    """#97 (5): cifras con moneda o las palabras importe/tarifa/euros lanzan ValidationDomainException."""
    with pytest.raises(ValidationDomainException):
        validate_templates(_templates(body="Cobras 20 euros"))
