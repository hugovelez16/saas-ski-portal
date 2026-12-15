"""Pruebas HTTP de contadores de avisos push por empresa en la API v2 (#100).

Ruta: GET /api/v2/admin/companies/{company_id}/notification-stats?from=YYYY-MM-DD&to=YYYY-MM-DD.
Respuesta: {company_id, from, to, sent, failed, discarded, pending, by_kind: {kind: {sent, failed}},
subscriptions: {active, disabled}, members_with_active_push, active_members} (#458: los dos ultimos
son de estado actual y no dependen de from/to).

Reglas: R-EMP-45 (lectura de datos de empresa solo para el PA; manager y worker 403), R-ACC-47 (en modo
"ver como" el PA no obtiene la lectura), ADR-0004 (aislamiento multiempresa: solo eventos y suscripciones de
la empresa de la ruta), #100 (contadores: eventos por estado y kind dentro de [from, to] en UTC, suscripciones
de miembros activos, rango maximo 90 dias, por defecto ultimos 30 dias, sin datos sensibles: ni title, body,
endpoint, p256dh ni auth). Cuerpos y respuestas en snake_case (ADR-0008).

Los secretos de prueba (endpoints, claves push) se generan con secrets.token_urlsafe() en cada test.
"""

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import models
import pytest

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
VIEW_AS_MANAGER = {"view_as": "manager"}

FROM = "2026-11-01"
TO = "2026-11-30"
IN_RANGE = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)

FORBIDDEN_KEYS = {"title", "body", "endpoint", "p256dh", "auth"}


def _base(company_id) -> str:
    # Prefijo /v2 como el resto de tests v2 (el gateway antepone /api).
    return f"/v2/admin/companies/{company_id}/notification-stats"


def _event(db, company, target, kind: str, status: str, created_at: datetime, title: str | None = None):
    row = models.NotificationEvent(
        company_id=company.id,
        kind=kind,
        target_user_id=target.id,
        title=title or f"Titulo {secrets.token_urlsafe(6)}",
        body=f"Cuerpo {secrets.token_urlsafe(6)}",
        url="/mis-turnos",
        status=status,
        created_at=created_at,
    )
    db.add(row)
    db.commit()
    return row


def _subscription(db, user, disabled_at: datetime | None = None, *, endpoint: str | None = None):
    row = models.PushSubscription(
        user_id=user.id,
        endpoint=endpoint or f"https://push.example.test/send/{secrets.token_urlsafe(12)}",
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        created_at=datetime.now(UTC),
        disabled_at=disabled_at,
    )
    db.add(row)
    db.commit()
    return row


def _preferences(db, user, company, push_enabled: bool = True):
    """Fila de preferencias push de un miembro en una empresa (#458)."""
    row = models.PushPreferences(company_id=company.id, user_id=user.id, push_enabled=push_enabled)
    db.add(row)
    db.commit()
    return row


def _kind(body: dict, kind: str) -> dict:
    """Contador de un kind; un kind sin eventos enviados o fallidos cuenta como cero."""
    return body["by_kind"].get(kind, {"sent": 0, "failed": 0})


def _keys(node) -> set[str]:
    """Todas las claves de un JSON anidado."""
    found: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            found.add(key)
            found |= _keys(value)
    elif isinstance(node, list):
        for item in node:
            found |= _keys(item)
    return found


@pytest.fixture
def world(db):
    """Empresa con manager y worker activos; empresa ajena con su propio manager; un PA que no es miembro."""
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


# --- Contadores y forma de la respuesta (#100) ---


def test_pa_recibe_contadores_por_estado_kind_y_suscripciones(client, db, world):
    """#100: el PA recibe los contadores por estado, by_kind (sent/failed) y suscripciones activas/deshabilitadas."""
    company = world["company"]
    manager = world["manager"]
    worker = world["worker"]
    _event(db, company, worker, "work_log_assigned", "enviado", IN_RANGE)
    _event(db, company, worker, "work_log_assigned", "enviado", IN_RANGE)
    _event(db, company, worker, "work_log_assigned", "fallido", IN_RANGE)
    _event(db, company, worker, "work_log_changed", "enviado", IN_RANGE)
    _event(db, company, worker, "work_log_changed", "descartado", IN_RANGE)
    _event(db, company, manager, "broadcast", "fallido", IN_RANGE)
    _event(db, company, manager, "broadcast", "pendiente", IN_RANGE)
    _subscription(db, manager)
    _subscription(db, manager, disabled_at=datetime(2026, 11, 10, 9, 0, tzinfo=UTC))
    _subscription(db, worker)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {
        "company_id",
        "from",
        "to",
        "sent",
        "failed",
        "discarded",
        "pending",
        "by_kind",
        "subscriptions",
        "members_with_active_push",
        "active_members",
    }
    assert body["company_id"] == str(company.id)
    assert body["from"] == FROM
    assert body["to"] == TO
    assert body["sent"] == 3
    assert body["failed"] == 2
    assert body["discarded"] == 1
    assert body["pending"] == 1
    assert _kind(body, "work_log_assigned") == {"sent": 2, "failed": 1}
    assert _kind(body, "work_log_changed") == {"sent": 1, "failed": 0}
    assert _kind(body, "broadcast") == {"sent": 0, "failed": 1}
    # #100: active = suscripciones sin disabled_at; disabled = deshabilitadas dentro del periodo.
    assert body["subscriptions"] == {"active": 2, "disabled": 1}
    # #458: manager y worker activos de la empresa.
    assert body["active_members"] == 2


# --- Aislamiento multiempresa y miembros activos (ADR-0004, #100) ---


def test_solo_cuenta_eventos_y_suscripciones_de_la_empresa_pedida(client, db, world):
    """ADR-0004, #100: eventos y suscripciones de otra empresa no suman en la empresa consultada."""
    company = world["company"]
    other = world["other"]
    other_manager = world["other_manager"]
    manager = world["manager"]
    _event(db, company, manager, "broadcast", "enviado", IN_RANGE)
    for _ in range(5):
        _event(db, other, other_manager, "broadcast", "enviado", IN_RANGE)
    _event(db, other, other_manager, "broadcast", "fallido", IN_RANGE)
    _subscription(db, manager)
    _subscription(db, other_manager)
    _subscription(db, other_manager, disabled_at=datetime(2026, 11, 12, tzinfo=UTC))
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["sent"] == 1
    assert body["failed"] == 0
    assert _kind(body, "broadcast") == {"sent": 1, "failed": 0}
    assert body["subscriptions"] == {"active": 1, "disabled": 0}


def test_suscripcion_de_miembro_inactivo_no_cuenta(client, db, world):
    """#100: solo suscripciones de miembros ACTIVOS de la empresa; un miembro inactivo no suma."""
    company = world["company"]
    manager = world["manager"]
    inactive = make_user(db)
    make_member(db, inactive, company, role="worker", is_active=False)
    _subscription(db, manager)
    _subscription(db, inactive)
    _subscription(db, inactive, disabled_at=datetime(2026, 11, 12, tzinfo=UTC))
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    assert resp.json()["subscriptions"] == {"active": 1, "disabled": 0}


def test_evento_fuera_del_rango_no_cuenta(client, db, world):
    """#100: eventos con created_at fuera de [from, to] no suman; los dias extremos (UTC) si."""
    company = world["company"]
    worker = world["worker"]
    _event(db, company, worker, "work_log_assigned", "enviado", datetime(2026, 11, 1, 0, 0, tzinfo=UTC))
    _event(db, company, worker, "work_log_assigned", "enviado", datetime(2026, 11, 30, 23, 59, tzinfo=UTC))
    _event(db, company, worker, "work_log_assigned", "enviado", datetime(2026, 10, 31, 23, 59, tzinfo=UTC))
    _event(db, company, worker, "work_log_assigned", "enviado", datetime(2026, 12, 1, 0, 0, tzinfo=UTC))
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    assert resp.json()["sent"] == 2


def test_suscripcion_deshabilitada_fuera_del_periodo_no_aparece_como_disabled(client, db, world):
    """#100: disabled solo cuenta las deshabilitadas dentro del periodo; las activas no dependen del periodo."""
    company = world["company"]
    manager = world["manager"]
    _subscription(db, manager, disabled_at=datetime(2026, 6, 1, tzinfo=UTC))
    _subscription(db, manager)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    assert resp.json()["subscriptions"]["disabled"] == 0
    assert resp.json()["subscriptions"]["active"] == 1


# --- Miembros con push activo (#458) ---
# Cuenta miembros activos con push_enabled=True en la empresa y al menos una suscripcion sin disabled_at.


def test_suscripcion_activa_sin_preferencias_no_cuenta(client, db, world):
    """#458: una suscripcion activa sin fila de preferencias (push apagado por defecto) no cuenta."""
    _subscription(db, world["manager"])
    _subscription(db, world["worker"])
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2


def test_preferencias_activas_sin_suscripcion_no_cuentan(client, db, world):
    """#458: push_enabled=True sin ninguna suscripcion no cuenta como miembro con push activo."""
    _preferences(db, world["manager"], world["company"], push_enabled=True)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2


def test_preferencias_activas_con_suscripcion_activa_cuentan(client, db, world):
    """#458: push_enabled=True y una suscripcion activa cuentan como un miembro con push activo."""
    manager = world["manager"]
    _preferences(db, manager, world["company"], push_enabled=True)
    _subscription(db, manager)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 1
    assert body["active_members"] == 2


def test_preferencias_desactivadas_con_suscripcion_activa_no_cuentan(client, db, world):
    """#458: push_enabled=False con suscripcion activa no cuenta."""
    manager = world["manager"]
    _preferences(db, manager, world["company"], push_enabled=False)
    _subscription(db, manager)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2


def test_preferencias_activas_con_solo_suscripcion_deshabilitada_no_cuentan(client, db, world):
    """#458: push_enabled=True con unicamente suscripciones deshabilitadas (disabled_at) no cuenta."""
    manager = world["manager"]
    _preferences(db, manager, world["company"], push_enabled=True)
    _subscription(db, manager, disabled_at=datetime(2026, 11, 12, tzinfo=UTC))
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2


def test_dos_suscripciones_activas_del_mismo_miembro_cuentan_una_vez(client, db, world):
    """#458: el contador cuenta miembros, no dispositivos: dos suscripciones activas del mismo miembro suman 1."""
    manager = world["manager"]
    _preferences(db, manager, world["company"], push_enabled=True)
    _subscription(db, manager)
    _subscription(db, manager)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 1
    assert body["active_members"] == 2


def test_preferencias_de_otra_empresa_no_cuentan(client, db, world):
    """#458, ADR-0004: preferencias activas en otra empresa no cuentan para la empresa consultada, aunque la
    persona sea miembro de ambas; y un miembro de otra empresa con todo activo tampoco suma."""
    company = world["company"]
    other = world["other"]
    other_manager = world["other_manager"]
    manager = world["manager"]
    # La misma persona es miembro de la empresa ajena con preferencias y suscripcion activas.
    make_member(db, manager, other, role="worker")
    _preferences(db, manager, other, push_enabled=True)
    _subscription(db, manager)
    # Miembro de la empresa ajena con todo activo.
    _preferences(db, other_manager, other, push_enabled=True)
    _subscription(db, other_manager)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2

    # Control: la misma persona con preferencias activas en la empresa consultada si cuenta.
    _preferences(db, manager, company, push_enabled=True)
    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    assert resp.json()["members_with_active_push"] == 1


def test_miembro_inactivo_con_push_activo_no_cuenta(client, db, world):
    """#458, #100: un miembro inactivo con preferencias activas y suscripcion no cuenta ni suma a active_members."""
    company = world["company"]
    inactive = make_user(db)
    make_member(db, inactive, company, role="worker", is_active=False)
    _preferences(db, inactive, company, push_enabled=True)
    _subscription(db, inactive)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["members_with_active_push"] == 0
    assert body["active_members"] == 2


# --- Autorizacion (R-EMP-45, R-ACC-47) ---


@pytest.mark.parametrize("actor", ["manager", "worker"], ids=["manager_propia_empresa", "worker"])
def test_manager_y_worker_reciben_403(client, db, world, actor):
    """R-EMP-45, #100: solo el PA lee los contadores; el manager (incluso de la propia empresa) y el worker reciben 403."""
    company = world["company"]
    _event(db, company, world["worker"], "broadcast", "enviado", IN_RANGE)
    as_user(client, world[actor], company)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 403, resp.text


def test_pa_en_ver_como_recibe_403(client, db, world):
    """R-ACC-47, #100: en modo "ver como" el PA no obtiene los contadores de la empresa."""
    company = world["company"]
    _event(db, company, world["worker"], "broadcast", "enviado", IN_RANGE)
    as_user(client, world["pa"], company, claims=VIEW_AS_MANAGER)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 403, resp.text


def test_lectura_sin_sesion_es_401(client, db, world):
    """#100: sin sesion la consulta responde 401."""
    client.cookies.clear()

    resp = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})

    assert resp.status_code == 401, resp.text


# --- Validacion de parametros (#100) ---


def test_from_posterior_a_to_es_422(client, world):
    """#100: from > to responde 422."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": TO, "to": FROM})

    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize("params", [{"to": "9999-12-31"}, {"to": "0001-01-01"}, {"from": "9999-12-31", "to": "9999-12-31"}])
def test_fechas_extremas_son_422_y_no_500(client, world, params):
    """#100: fechas en el limite del calendario no desbordan: responden 422."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params=params)

    assert resp.status_code == 422, resp.text


def test_rango_mayor_de_90_dias_es_422(client, world):
    """#100: un rango de mas de 90 dias responde 422 (120 dias de diferencia)."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params={"from": "2026-01-01", "to": "2026-05-01"})

    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-13-45", "to": TO},
        {"from": "2026/11/01", "to": TO},
        {"from": "ayer", "to": TO},
        {"from": FROM, "to": "30-11-2026"},
    ],
    ids=["fecha_imposible", "separador_barra", "texto", "formato_dmy"],
)
def test_fechas_mal_formadas_son_422(client, world, params):
    """#100: fechas que no son YYYY-MM-DD validas responden 422."""
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(world["company"].id), params=params)

    assert resp.status_code == 422, resp.text


# --- Empresa inexistente (#100) ---


def test_empresa_inexistente_es_404(client, world):
    """#100: consultar contadores de una empresa inexistente responde 404.

    Se comprueba antes que la ruta responde 200 para una empresa existente, para que el 404 no pase
    solo porque la ruta no existe.
    """
    as_user(client, world["pa"], claims=PA_CLAIMS)
    existente = client.get(_base(world["company"].id), params={"from": FROM, "to": TO})
    assert existente.status_code == 200, existente.text

    resp = client.get(_base(uuid.uuid4()), params={"from": FROM, "to": TO})

    assert resp.status_code == 404, resp.text


# --- Sin datos sensibles (#100) ---


def test_respuesta_no_contiene_title_body_endpoint_p256dh_ni_auth(client, db, world):
    """#100: la respuesta no incluye contenido ni datos de suscripcion, ni como clave ni como valor."""
    company = world["company"]
    manager = world["manager"]
    titulo = "Titulo confidencial de prueba"
    cuerpo = "Cuerpo confidencial de prueba"
    _event(db, company, manager, "broadcast", "enviado", IN_RANGE, title=titulo)
    endpoint = f"https://push.example.test/send/{secrets.token_urlsafe(12)}"
    sub = _subscription(db, manager, endpoint=endpoint)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id), params={"from": FROM, "to": TO})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert not (_keys(body) & FORBIDDEN_KEYS)
    assert titulo not in resp.text
    assert cuerpo not in resp.text
    assert endpoint not in resp.text
    assert sub.p256dh not in resp.text
    assert sub.auth not in resp.text


# --- Periodo por defecto (#100) ---


def test_sin_from_ni_to_usa_los_ultimos_30_dias(client, db, world):
    """#100: sin from ni to se cuentan los ultimos 30 dias; un evento de hace 40 dias no suma y uno de hace 5 si."""
    company = world["company"]
    worker = world["worker"]
    now = datetime.now(UTC)
    _event(db, company, worker, "work_log_assigned", "enviado", now - timedelta(days=5))
    _event(db, company, worker, "work_log_assigned", "enviado", now - timedelta(days=40))
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.get(_base(company.id))

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["to"] == now.date().isoformat()
    assert body["sent"] == 1
    assert _kind(body, "work_log_assigned") == {"sent": 1, "failed": 0}
