"""Confirmacion de sobrecoste y topes duros de plan por API v2 (#280, R-MOD-22, R-MOD-23, R-MEM-24).

Verde y Azul no bloquean al superar los incluidos: devuelven 409 con `plan_limit` (coste extra, pico proyectado
y sugerencia de subida) hasta que la operacion se repite con `confirm_over_limit=true`, y entonces se audita
`member.over_limit_confirmed`. Pista Roja tiene tope duro de 50 monitores (409 `plan_hard_limit`, con o sin
confirmacion). Los planes personalizados mantienen el bloqueo duro de siempre, sin `plan_limit`.

Las invitaciones pendientes cuentan en el coste de Verde/Azul pero no ocupan plaza ni suben el pico. Aceptar una
invitacion no bloquea en Verde/Azul (`soft_limits=False`) y si en Roja y en planes personalizados.

Cada prueba usa la API real (TestClient) y la sesion `db`; el envio de correo de invitaciones se captura con el
mismo mecanismo que tests/routers/v2/test_v2_invitations.py.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import email_utils
import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

OVER_LIMIT_CODE = "plan_limit_confirmation_required"
HARD_LIMIT_CODE = "plan_hard_limit"
OVER_LIMIT_ACTION = "member.over_limit_confirmed"
MSG_CUSTOM_LIMIT = "La empresa ha alcanzado el limite de monitores de su plan"
MSG_ROJA_HARD = "Pista Roja admite como maximo 50 monitores activos a la vez. Para mas, consulta Pista Negra"


# --- Fixtures y helpers ---


@pytest.fixture
def sent_emails(monkeypatch):
    """Captura correos enviados por `email_utils.send_company_invitation_email` sin usar SMTP."""
    captured: list[dict] = []

    async def _fake_send(email, *, company_name: str, inviter_name: str, token: str):
        captured.append({"email": str(email), "token": token})

    monkeypatch.setattr(email_utils, "send_company_invitation_email", _fake_send)
    return captured


def _seed_workers(db, company, count: int) -> list:
    workers = []
    for _ in range(count):
        user = make_user(db)
        make_member(db, user, company, role="worker", is_active=True)
        workers.append(user)
    return workers


def _company_with_plan(db, plan: str | None, *, managers: int = 1, workers: int = 0, settings: dict | None = None):
    """Empresa con `settings._platform.plan` (o `settings` completo) y miembros activos de partida."""
    company = make_company(db, settings=settings if settings is not None else {"_platform": {"plan": plan}})
    first_manager = None
    for _ in range(managers):
        manager = make_user(db)
        make_member(db, manager, company, role="manager", is_active=True)
        first_manager = first_manager or manager
    _seed_workers(db, company, workers)
    return company, first_manager


def _pa(db):
    return make_user(db, role="admin")


def _over_limit_rows(db, company=None):
    db.expire_all()
    query = db.query(models.AuditLog).filter(models.AuditLog.action == OVER_LIMIT_ACTION)
    if company is not None:
        query = query.filter(models.AuditLog.company_id == company.id)
    return query.all()


def _peak(db, company):
    """Fila del pico del mes en curso (Europe/Madrid, dia 1) o None."""
    db.expire_all()
    month = datetime.now(ZoneInfo("Europe/Madrid")).date().replace(day=1)
    return db.query(models.CompanyMonthlyUsage).filter_by(company_id=company.id, month=month).first()


def _member_count(db, company, role: str) -> int:
    db.expire_all()
    return (
        db.query(models.CompanyMember)
        .filter_by(company_id=company.id, role=models.CompanyRole(role), is_active=True)
        .count()
    )


# --- Alta de monitores: Verde y Azul (R-MOD-22, R-MOD-23) ---


@pytest.mark.parametrize(
    ("plan", "included", "unit_price", "monthly_fee"),
    [
        ("pista_verde", 10, 9, 129),
        ("pista_azul", 25, 7, 249),
    ],
)
def test_alta_sobre_incluidos_devuelve_409_con_coste_y_pico_proyectado(
    db, client, plan, included, unit_price, monthly_fee
):
    """#280 (R-MOD-22, R-MOD-23): el monitor que supera los incluidos da 409 con plan_limit y no crea el miembro."""
    company, _ = _company_with_plan(db, plan, workers=included)
    pa = _pa(db)
    candidate = make_user(db, email=f"candidato.{plan}@sierra.es")
    as_user(client, pa)

    resp = client.post(f"/v2/companies/{company.id}/members", json={"email": candidate.email})

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == (
        f"Superas los {included} monitores de tu plan. Este mes se cobrara {unit_price} EUR por cada monitor adicional"
    )
    plan_limit = resp.json()["plan_limit"]
    assert plan_limit["code"] == OVER_LIMIT_CODE
    assert plan_limit["plan"] == plan
    assert plan_limit["role"] == "worker"
    assert plan_limit["included"] == included
    assert plan_limit["projected_count"] == included + 1
    assert plan_limit["extra_members"] == 1
    assert plan_limit["unit_price"] == unit_price
    assert plan_limit["extra_cost"] == unit_price
    assert plan_limit["monthly_total"] == monthly_fee + unit_price
    assert plan_limit["projected_peak_monitors"] == included + 1
    assert plan_limit["projected_peak_managers"] == 1
    assert plan_limit["pending_invitations"] == 0
    assert plan_limit["upgrade_suggestion"] is None
    # Sin confirmacion no hay miembro, ni auditoria, ni pico guardado
    assert db.query(models.CompanyMember).filter_by(user_id=candidate.id).count() == 0
    assert _over_limit_rows(db, company) == []
    assert _peak(db, company) is None


def test_alta_con_confirmacion_responde_201_audita_y_sube_el_pico(db, client):
    """#280 (R-MOD-22, R-AUD-01): con confirm_over_limit=true el alta sobre Verde es 201 y deja member.over_limit_confirmed."""
    company, _ = _company_with_plan(db, "pista_verde", workers=10)
    pa = _pa(db)
    candidate = make_user(db, email="confirmado.verde@sierra.es")
    as_user(client, pa)

    resp = client.post(
        f"/v2/companies/{company.id}/members",
        json={"email": candidate.email, "confirm_over_limit": True},
    )

    assert resp.status_code == 201, resp.text
    rows = _over_limit_rows(db, company)
    assert len(rows) == 1
    assert rows[0].actor_user_id == pa.id
    assert rows[0].target_user_id == candidate.id
    assert rows[0].reason == "add"
    assert rows[0].new_value["extra_cost"] == 9
    assert _peak(db, company).peak_monitors == 11


def test_alta_sobre_el_tope_con_sugerencia_de_subida_a_azul(db, client):
    """#280 (R-MOD-26): Verde con 30 monitores y 1 responsable sugiere Azul (309 frente a 284)."""
    company, _ = _company_with_plan(db, "pista_verde", workers=29)
    pa = _pa(db)
    candidate = make_user(db, email="sugerencia.azul@sierra.es")
    as_user(client, pa)

    resp = client.post(f"/v2/companies/{company.id}/members", json={"email": candidate.email})

    assert resp.status_code == 409, resp.text
    plan_limit = resp.json()["plan_limit"]
    assert plan_limit["projected_count"] == 30
    assert plan_limit["extra_cost"] == 180
    assert plan_limit["monthly_total"] == 309
    assert plan_limit["upgrade_suggestion"] == {"plan": "pista_azul", "current_total": 309, "upgrade_total": 284}


def test_alta_de_responsable_por_cambio_de_rol_sobre_el_incluido_pide_confirmacion(db, client):
    """#280 (R-MOD-22): Verde incluye 1 responsable; el segundo (promocion) da 409 y con confirmacion audita role_change."""
    company, _ = _company_with_plan(db, "pista_verde", managers=1, workers=1)
    worker_membership = (
        db.query(models.CompanyMember).filter_by(company_id=company.id, role=models.CompanyRole.worker).one()
    )
    pa = _pa(db)
    as_user(client, pa)
    url = f"/v2/companies/{company.id}/members/{worker_membership.user_id}/role"

    resp = client.put(url, json={"role": "manager"})

    assert resp.status_code == 409, resp.text
    plan_limit = resp.json()["plan_limit"]
    assert plan_limit["code"] == OVER_LIMIT_CODE
    assert plan_limit["role"] == "manager"
    assert plan_limit["included"] == 1
    assert plan_limit["unit_price"] == 50
    assert plan_limit["extra_cost"] == 50
    assert plan_limit["monthly_total"] == 179
    assert plan_limit["projected_peak_managers"] == 2
    assert _member_count(db, company, "manager") == 1
    assert _over_limit_rows(db, company) == []

    resp = client.put(url, json={"role": "manager", "confirm_over_limit": True})

    assert resp.status_code == 200, resp.text
    rows = _over_limit_rows(db, company)
    assert [row.reason for row in rows] == ["role_change"]
    assert _member_count(db, company, "manager") == 2


def test_reactivacion_sobre_el_tope_pide_confirmacion_y_audita_reactivation(db, client):
    """#280 (R-MOD-22): reactivar un worker inactivo que supera los incluidos de Verde pide confirmacion."""
    company, _ = _company_with_plan(db, "pista_verde", workers=10)
    inactive = make_user(db)
    make_member(db, inactive, company, role="worker", is_active=False)
    pa = _pa(db)
    as_user(client, pa)
    url = f"/v2/companies/{company.id}/members/{inactive.id}/status"

    resp = client.put(url, json={"is_active": True})

    assert resp.status_code == 409, resp.text
    assert resp.json()["plan_limit"]["code"] == OVER_LIMIT_CODE
    assert resp.json()["plan_limit"]["extra_cost"] == 9

    resp = client.put(url, json={"is_active": True, "confirm_over_limit": True})

    assert resp.status_code == 200, resp.text
    assert [row.reason for row in _over_limit_rows(db, company)] == ["reactivation"]


# --- Invitaciones: pendientes en el coste, sin subir el pico (R-MEM-24, R-MOD-23) ---


def test_invitacion_pendiente_cuenta_en_el_coste_y_no_sube_el_pico(db, client, sent_emails):
    """#280 (R-MOD-23, R-MEM-24): las pendientes entran en el coste al invitar, pero no suben el pico."""
    company, manager = _company_with_plan(db, "pista_verde", workers=9)
    first = make_user(db, email="pendiente.uno@sierra.es")
    second = make_user(db, email="pendiente.dos@sierra.es")
    as_user(client, manager, company)

    resp_first = client.post(f"/v2/companies/{company.id}/invitations", json={"email": first.email})

    assert resp_first.status_code == 201, resp_first.text
    assert _peak(db, company) is None or _peak(db, company).peak_monitors == 0

    resp_second = client.post(f"/v2/companies/{company.id}/invitations", json={"email": second.email})

    assert resp_second.status_code == 409, resp_second.text
    plan_limit = resp_second.json()["plan_limit"]
    assert plan_limit["code"] == OVER_LIMIT_CODE
    assert plan_limit["pending_invitations"] == 1
    assert plan_limit["projected_count"] == 11
    assert plan_limit["extra_cost"] == 9
    assert plan_limit["projected_peak_monitors"] == 10
    assert len(sent_emails) == 1


def test_invitacion_con_confirmacion_audita_invitation(db, client, sent_emails):
    """#280 (R-AUD-01): invitar sobre el coste con confirmacion crea la invitacion y audita reason invitation."""
    company, manager = _company_with_plan(db, "pista_verde", workers=10)
    invitee = make_user(db, email="invitado.coste@sierra.es")
    as_user(client, manager, company)

    resp = client.post(
        f"/v2/companies/{company.id}/invitations",
        json={"email": invitee.email, "confirm_over_limit": True},
    )

    assert resp.status_code == 201, resp.text
    rows = _over_limit_rows(db, company)
    assert [row.reason for row in rows] == ["invitation"]
    assert rows[0].target_user_id is None or rows[0].target_user_id == invitee.id
    assert len(sent_emails) == 1


# --- Aceptar invitacion: no bloquea en Verde/Azul; si en Roja y personalizado (R-MEM-24, R-MOD-22) ---


@pytest.mark.parametrize(("plan", "included"), [("pista_verde", 10), ("pista_azul", 25)])
def test_aceptar_invitacion_no_bloquea_en_verde_ni_azul(db, client, sent_emails, plan, included):
    """#280 (R-MEM-24): aceptar no bloquea en Verde/Azul aunque se supere el incluido; sube el pico y no audita."""
    company, manager = _company_with_plan(db, plan, workers=included - 1)
    invitee = make_user(db, email=f"aceptar.{plan}@sierra.es")
    as_user(client, manager, company)
    assert client.post(f"/v2/companies/{company.id}/invitations", json={"email": invitee.email}).status_code == 201
    token = sent_emails[0]["token"]
    # Llega otro monitor (ocupa la ultima plaza incluida) antes de que acepte el invitado
    pa = _pa(db)
    as_user(client, pa)
    extra = make_user(db, email=f"ocupa.plaza.{plan}@sierra.es")
    assert client.post(f"/v2/companies/{company.id}/members", json={"email": extra.email}).status_code == 201

    as_user(client, invitee, None)
    resp = client.post("/v2/invitations/accept", json={"token": token})

    assert resp.status_code == 200, resp.text
    assert _member_count(db, company, "worker") == included + 1
    assert _over_limit_rows(db, company) == []
    assert _peak(db, company).peak_monitors == included + 1


def test_aceptar_invitacion_en_roja_bloquea_en_el_tope_duro(db, client, sent_emails):
    """#280 (R-MEM-24): en Roja aceptar una invitacion que supera 50 monitores da 409 plan_hard_limit."""
    company, manager = _company_with_plan(db, "pista_roja", workers=49)
    invitee = make_user(db, email="aceptar.roja@sierra.es")
    as_user(client, manager, company)
    assert client.post(f"/v2/companies/{company.id}/invitations", json={"email": invitee.email}).status_code == 201
    token = sent_emails[0]["token"]
    pa = _pa(db)
    as_user(client, pa)
    extra = make_user(db, email="ocupa.roja@sierra.es")
    assert client.post(f"/v2/companies/{company.id}/members", json={"email": extra.email}).status_code == 201

    as_user(client, invitee, None)
    resp = client.post("/v2/invitations/accept", json={"token": token})

    assert resp.status_code == 409, resp.text
    assert resp.json()["plan_limit"]["code"] == HARD_LIMIT_CODE
    assert resp.json()["plan_limit"]["contact_plan"] == "pista_negra"


def test_aceptar_invitacion_en_personalizado_bloquea_como_hoy(db, client, sent_emails):
    """#280 (R-MOD-22): un plan personalizado con limites bloquea al aceptar, sin payload plan_limit."""
    # Limite personalizado de 2 monitores: 1 worker de partida + 1 manager
    company, manager = _company_with_plan(
        db, None, workers=1, settings={"_platform": {"plan": "a medida", "limits": {"max_monitors": 2}}}
    )
    invitee = make_user(db, email="aceptar.medida@sierra.es")
    as_user(client, manager, company)
    assert client.post(f"/v2/companies/{company.id}/invitations", json={"email": invitee.email}).status_code == 201
    token = sent_emails[0]["token"]
    pa = _pa(db)
    as_user(client, pa)
    extra = make_user(db, email="ocupa.medida@sierra.es")
    assert client.post(f"/v2/companies/{company.id}/members", json={"email": extra.email}).status_code == 201

    as_user(client, invitee, None)
    resp = client.post("/v2/invitations/accept", json={"token": token})

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_CUSTOM_LIMIT
    assert "plan_limit" not in resp.json()


def test_pendientes_no_cuentan_para_el_tope_duro_de_roja(db, client, sent_emails):
    """#280 (R-MEM-24): en Roja las invitaciones pendientes no cuentan para el tope de 50 monitores al invitar."""
    company, manager = _company_with_plan(db, "pista_roja", workers=49)
    first = make_user(db, email="roja.pendiente.uno@sierra.es")
    second = make_user(db, email="roja.pendiente.dos@sierra.es")
    as_user(client, manager, company)

    assert client.post(f"/v2/companies/{company.id}/invitations", json={"email": first.email}).status_code == 201
    assert client.post(f"/v2/companies/{company.id}/invitations", json={"email": second.email}).status_code == 201


# --- Pista Roja: tope duro de 50 monitores (R-MOD-22, R-MOD-26) ---


@pytest.mark.parametrize("confirm", [False, True])
def test_roja_monitor_51_da_409_con_o_sin_confirmacion(db, client, confirm):
    """#280 (R-MOD-22, R-MOD-26): Pista Roja admite 50 monitores; el 51 da 409 plan_hard_limit con contact_plan."""
    company, _ = _company_with_plan(db, "pista_roja", workers=50)
    pa = _pa(db)
    candidate = make_user(db, email="monitor.51.roja@sierra.es")
    as_user(client, pa)
    body = {"email": candidate.email, "confirm_over_limit": confirm}

    resp = client.post(f"/v2/companies/{company.id}/members", json=body)

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_ROJA_HARD
    plan_limit = resp.json()["plan_limit"]
    assert plan_limit["code"] == HARD_LIMIT_CODE
    assert plan_limit["plan"] == "pista_roja"
    assert plan_limit["limit"] == 50
    assert plan_limit["contact_plan"] == "pista_negra"
    assert db.query(models.CompanyMember).filter_by(user_id=candidate.id).count() == 0
    assert _over_limit_rows(db, company) == []


def test_roja_con_49_monitores_admite_el_alta_sin_confirmacion(db, client):
    """#280 (R-MOD-22): Pista Roja no pide confirmacion mientras no supere 50 monitores activos."""
    company, _ = _company_with_plan(db, "pista_roja", workers=49)
    pa = _pa(db)
    candidate = make_user(db, email="monitor.50.roja@sierra.es")
    as_user(client, pa)

    resp = client.post(f"/v2/companies/{company.id}/members", json={"email": candidate.email})

    assert resp.status_code == 201, resp.text


# --- Plan personalizado: bloqueo duro como hoy (R-MOD-22) ---


def test_personalizado_bloquea_el_alta_aunque_se_confirme(db, client):
    """#280 (R-MOD-22): un plan personalizado con limites no usa confirmacion: 409 duro, sin plan_limit."""
    company, _ = _company_with_plan(
        db, None, workers=2, settings={"_platform": {"plan": "a medida", "limits": {"max_monitors": 2}}}
    )
    pa = _pa(db)
    candidate = make_user(db, email="monitor.medida@sierra.es")
    as_user(client, pa)

    resp = client.post(
        f"/v2/companies/{company.id}/members",
        json={"email": candidate.email, "confirm_over_limit": True},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_CUSTOM_LIMIT
    assert "plan_limit" not in resp.json()
    assert _over_limit_rows(db, company) == []


# --- Aislamiento, rol, autenticacion y validacion (R-MOD-22, ADR-0004) ---


def test_manager_de_otra_empresa_no_puede_confirmar_sobre_empresa_ajena(db, client, sent_emails):
    """#280 (ADR-0004, aislamiento multiempresa): un manager de A con confirmacion sobre B no crea nada ni audita."""
    company_a, manager_a = _company_with_plan(db, "pista_verde", workers=0)
    company_b, _ = _company_with_plan(db, "pista_verde", workers=10)
    invitee = make_user(db, email="ajeno.empresa.b@sierra.es")
    as_user(client, manager_a, company_a)

    resp = client.post(
        f"/v2/companies/{company_b.id}/invitations",
        json={"email": invitee.email, "confirm_over_limit": True},
    )

    assert resp.status_code in (403, 404), resp.text
    assert _over_limit_rows(db, company_b) == []
    assert _over_limit_rows(db) == []
    assert sent_emails == []


def test_manager_no_puede_dar_de_alta_con_confirmacion_porque_el_alta_es_solo_pa(db, client):
    """#280 (R-MOD-22): el alta de miembros es solo PA; un manager recibe 403 aunque confirme el sobrecoste."""
    company, manager = _company_with_plan(db, "pista_verde", workers=10)
    candidate = make_user(db, email="alta.manager.403@sierra.es")
    as_user(client, manager, company)

    resp = client.post(
        f"/v2/companies/{company.id}/members",
        json={"email": candidate.email, "confirm_over_limit": True},
    )

    assert resp.status_code == 403, resp.text
    assert _over_limit_rows(db, company) == []


def test_alta_sin_autenticacion_responde_401(db, client):
    """#280 (R-MOD-22): sin sesion no se evalua el limite: 401."""
    company, _ = _company_with_plan(db, "pista_verde", workers=10)
    candidate = make_user(db, email="sin.sesion@sierra.es")
    client.cookies.clear()

    resp = client.post(
        f"/v2/companies/{company.id}/members",
        json={"email": candidate.email, "confirm_over_limit": True},
    )

    assert resp.status_code == 401, resp.text
    assert _over_limit_rows(db, company) == []


def test_confirm_over_limit_no_booleano_responde_422(db, client):
    """#280 (R-MOD-22): confirm_over_limit debe ser booleano; un valor no booleano da 422."""
    company, _ = _company_with_plan(db, "pista_verde", workers=10)
    candidate = make_user(db, email="confirm.invalido@sierra.es")
    as_user(client, _pa(db))

    resp = client.post(
        f"/v2/companies/{company.id}/members",
        json={"email": candidate.email, "confirm_over_limit": "quizas"},
    )

    assert resp.status_code == 422, resp.text
    assert _over_limit_rows(db, company) == []
