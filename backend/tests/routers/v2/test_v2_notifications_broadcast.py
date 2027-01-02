"""Difusiones de avisos por el manager (issue #98, F3 push) en la API v2.

Ruta: POST /v2/companies/{company_id}/notifications/broadcast. Cuerpo {recipients, title, body, url}; 202 {event_count}.

Reglas: #98 (criterios 1 y 2), R-ACC-18 (sin membresia activa, 403), R-ACC-19 (empresa suspendida, 403 salvo PA),
R-ACC-23 (worker, 403), R-ACC-24 (sin modulo push_notifications, 403; el PA pasa), R-ACC-41 (cruce de empresas,
403), R-ACC-47 ("ver como", 403 tambien para el PA), R-MOD-11 (guardia de modulo), R-AUD-01 (auditoria de la
difusion: actor, empresa y numero de destinatarios, sin el texto), ADR-0004 (aislamiento multiempresa), ADR-0008
(cuerpos y respuestas en snake_case). Limite de 10 difusiones por empresa y hora con Redis (#98, criterio 1).

La cola de despacho se sustituye por un doble en memoria: ningun test envia notificaciones. El contador de Redis
se sustituye por un contador en memoria indexado por clave.
"""

import json
import secrets
import uuid

import models
import pytest
import redis_config
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
VIEW_AS_MANAGER = {"view_as": "manager"}
MANAGER_CLAIMS = {"role": "manager"}
WORKER_CLAIMS = {"role": "worker"}
PUSH_CODE = "push_notifications"
BROADCAST_KIND = "broadcast"
AUDIT_ACTION = "notification.broadcast"
MAX_PER_HOUR = 10


def _url(company_id) -> str:
    return f"/v2/companies/{company_id}/notifications/broadcast"


def _payload(recipients="all", **overrides) -> dict:
    payload = {
        "recipients": recipients,
        "title": f"Aviso {secrets.token_urlsafe(6)}",
        "body": f"Mensaje {secrets.token_urlsafe(8)}",
    }
    payload.update(overrides)
    return payload


def _push_module(db) -> models.AppModule:
    """Modulo push_notifications en el catalogo (alta por migracion en PostgreSQL; aqui se crea si falta)."""
    module = db.query(models.AppModule).filter_by(code_name=PUSH_CODE).first()
    if module is None:
        module = models.AppModule(code_name=PUSH_CODE, name="Notificaciones push", is_active=True)
        db.add(module)
        db.commit()
        db.refresh(module)
    return module


def _subscribe_push(db, company) -> None:
    """Suscripcion activa de la empresa al modulo push_notifications."""
    module = _push_module(db)
    exists = db.query(models.ModuleSubscription).filter_by(module_id=module.id, company_id=company.id).first()
    if exists is None:
        db.add(
            models.ModuleSubscription(
                module_id=module.id,
                company_id=company.id,
                status=models.SubscriptionStatus.active,
            )
        )
        db.commit()


def _broadcast_events(db):
    db.expire_all()
    return db.query(models.NotificationEvent).filter(models.NotificationEvent.kind == BROADCAST_KIND).all()


def _audit_rows(db, company_id=None):
    db.expire_all()
    query = db.query(models.AuditLog).filter(models.AuditLog.action == AUDIT_ACTION)
    if company_id is not None:
        query = query.filter(models.AuditLog.company_id == company_id)
    return query.all()


def _active_member_ids(db, company):
    db.expire_all()
    rows = (
        db.query(models.CompanyMember)
        .filter(models.CompanyMember.company_id == company.id, models.CompanyMember.is_active.is_(True))
        .all()
    )
    return {str(row.user_id) for row in rows}


@pytest.fixture
def world(db):
    """Empresa Norte (con manager, worker y miembro inactivo), empresa Sur ajena, empresa suspendida,
    empresa sin modulo y un PA que no es miembro de ninguna."""
    company = make_company(db, name="Escuela Norte")
    manager = make_user(db)
    make_member(db, manager, company, role="manager")
    worker = make_user(db)
    make_member(db, worker, company, role="worker")
    inactive = make_user(db)
    make_member(db, inactive, company, role="worker", is_active=False)

    other = make_company(db, name="Escuela Sur")
    other_manager = make_user(db)
    make_member(db, other_manager, other, role="manager")
    other_member = make_user(db)
    make_member(db, other_member, other, role="worker")

    suspended = make_company(db, name="Escuela Suspendida", is_active=False)
    suspended_manager = make_user(db)
    make_member(db, suspended_manager, suspended, role="manager")

    sin_modulo = make_company(db, name="Escuela Sin Modulo")
    sin_modulo_manager = make_user(db)
    make_member(db, sin_modulo_manager, sin_modulo, role="manager")

    for subscribed in (company, other, suspended):
        _subscribe_push(db, subscribed)

    return {
        "company": company,
        "manager": manager,
        "worker": worker,
        "inactive": inactive,
        "other": other,
        "other_manager": other_manager,
        "other_member": other_member,
        "suspended": suspended,
        "suspended_manager": suspended_manager,
        "sin_modulo": sin_modulo,
        "sin_modulo_manager": sin_modulo_manager,
        "pa": make_user(db, role="admin"),
    }


@pytest.fixture(autouse=True)
def queue_calls(monkeypatch):
    """Sustituye el encolado por un registro en memoria: ningun test despacha notificaciones."""
    calls: list[list[str]] = []

    def _record(self, event_ids):
        calls.append(list(event_ids))

    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", _record)
    return calls


@pytest.fixture
def redis_counter(monkeypatch):
    """Contador de difusiones en memoria, indexado por clave, en lugar de Redis."""
    counts: dict[str, int] = {}

    def _incr(key, ttl):
        counts[key] = counts.get(key, 0) + 1
        return counts[key]

    monkeypatch.setattr(redis_config.redis_manager, "incr_with_expire", _incr)
    return counts


# --- Criterio 1: destinatarios (202, 422) ---


def test_manager_con_todos_crea_un_evento_por_miembro_activo(client, db, world, queue_calls):
    """#98 criterio 1: 202 con recipients "all" crea un evento broadcast por miembro activo de su empresa,
    ninguno para el miembro inactivo ni para miembros de otra empresa; el lote se encola."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 202, resp.text
    expected = _active_member_ids(db, company)
    assert resp.json()["event_count"] == len(expected) == 2
    events = _broadcast_events(db)
    assert {str(e.target_user_id) for e in events} == expected
    assert str(world["inactive"].id) not in {str(e.target_user_id) for e in events}
    assert str(world["other_member"].id) not in {str(e.target_user_id) for e in events}
    assert all(str(e.company_id) == str(company.id) for e in events)
    assert {e.kind for e in events} == {BROADCAST_KIND}
    assert sorted(eid for batch in queue_calls for eid in batch) == sorted(str(e.id) for e in events)


def test_lista_de_user_id_crea_solo_esos_eventos(client, db, world):
    """#98 criterio 1: 202 con una lista de user_id crea solo los eventos de esos destinatarios."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload([str(world["worker"].id)]))

    assert resp.status_code == 202, resp.text
    assert resp.json()["event_count"] == 1
    events = _broadcast_events(db)
    assert [str(e.target_user_id) for e in events] == [str(world["worker"].id)]


@pytest.mark.parametrize(
    "target",
    ["inactive", "other_member", "unknown"],
    ids=["miembro_inactivo", "miembro_de_otra_empresa", "usuario_inexistente"],
)
def test_user_id_que_no_es_miembro_activo_responde_422_y_no_envia_nada(client, db, world, queue_calls, target):
    """#98 criterio 1: si algun user_id no es miembro activo de la empresa responde 422; no se crea evento,
    no se encola ni se audita."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    user_id = str(world[target].id) if target != "unknown" else str(uuid.uuid4())

    resp = client.post(_url(company.id), json=_payload([str(world["worker"].id), user_id]))

    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []
    assert _audit_rows(db) == []


def test_recipients_fuera_de_contrato_responde_422(client, db, world):
    """#98 criterio 1: recipients solo acepta "all" o una lista de user_id; cualquier otro valor responde 422."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("todos"))

    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []


def _errores_422(resp) -> list[dict]:
    detail = resp.json().get("detail")
    return detail if isinstance(detail, list) else []


def test_lista_con_501_destinatarios_responde_422_por_el_limite_y_no_envia(client, db, world, queue_calls):
    """#728 / regla: la lista de destinatarios admite como maximo 500 elementos; con 501 responde 422 por el limite
    (error too_long sobre recipients) y no se crea evento, no se encola ni se audita."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    recipients = [str(world["worker"].id)] + [str(uuid.uuid4()) for _ in range(500)]
    assert len(recipients) == 501

    resp = client.post(_url(company.id), json=_payload(recipients))

    assert resp.status_code == 422, resp.text
    errores = _errores_422(resp)
    assert any(
        error.get("type") == "too_long" and "recipients" in error.get("loc", []) and "500" in error.get("msg", "")
        for error in errores
    ), resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []
    assert _audit_rows(db, company.id) == []


def test_lista_con_500_destinatarios_no_falla_por_el_limite_de_longitud(client, db, world, queue_calls):
    """#728 / regla: exactamente 500 destinatarios estan dentro del limite. A nivel de esquema BroadcastIn no se
    rechaza por longitud; por HTTP, si falla, es por miembros inexistentes (422 sin error too_long) y no se envia."""
    from routers.v2.notification_schemas import BroadcastIn

    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    recipients = [str(uuid.uuid4()) for _ in range(500)]

    # Esquema: 500 elementos son validos (ningun error de longitud).
    esquema = BroadcastIn.model_validate(_payload(recipients))
    assert len(esquema.recipients) == 500

    resp = client.post(_url(company.id), json=_payload(recipients))

    assert all(error.get("type") != "too_long" for error in _errores_422(resp)), resp.text
    assert "too_long" not in resp.text
    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []


# --- Criterio 1: autorizacion (401, 403) ---


def test_worker_recibe_403_y_no_envia(client, db, world, queue_calls):
    """#98 criterio 1 / R-ACC-23: un worker recibe 403 y no se crea evento."""
    company = world["company"]
    as_user(client, world["worker"], company, claims=WORKER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 403, resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []


def test_manager_de_otra_empresa_recibe_403(client, db, world):
    """#98 criterio 1 / R-ACC-41 / ADR-0004: el manager de la empresa Sur no difunde en la empresa Norte."""
    company = world["company"]
    as_user(client, world["other_manager"], world["other"], claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 403, resp.text
    assert _broadcast_events(db) == []
    assert _audit_rows(db) == []


def test_empresa_suspendida_recibe_403_para_manager(client, db, world):
    """#98 criterio 1 / R-ACC-19: en empresa suspendida el manager (no PA) recibe 403."""
    company = world["suspended"]
    as_user(client, world["suspended_manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 403, resp.text
    assert _broadcast_events(db) == []


def test_ver_como_recibe_403_tambien_para_el_pa(client, db, world):
    """#98 criterio 1 / R-ACC-47: en modo "ver como" la difusion responde 403, tambien para el PA."""
    company = world["company"]
    as_user(client, world["pa"], company, claims=VIEW_AS_MANAGER)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 403, resp.text
    assert _broadcast_events(db) == []
    assert _audit_rows(db) == []


def test_sin_token_recibe_401(client, db, world):
    """#98 criterio 1: sin token la difusion responde 401 y no se crea evento."""
    client.cookies.clear()

    resp = client.post(_url(world["company"].id), json=_payload("all"))

    assert resp.status_code == 401, resp.text
    assert _broadcast_events(db) == []


# --- Criterio 1: modulo push_notifications (R-ACC-24) ---


def test_manager_sin_modulo_push_recibe_403(client, db, world):
    """#98 criterio 1 / R-ACC-24 / R-MOD-11: sin el modulo push_notifications activo en la empresa, 403."""
    company = world["sin_modulo"]
    as_user(client, world["sin_modulo_manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 403, resp.text
    assert _broadcast_events(db) == []


def test_pa_pasa_la_guardia_de_modulo_sin_suscripcion(client, db, world):
    """#98 criterio 1 / R-ACC-24: el PA actuando pasa aunque la empresa no tenga el modulo (202)."""
    company = world["sin_modulo"]
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.post(_url(company.id), json=_payload([str(world["sin_modulo_manager"].id)]))

    assert resp.status_code == 202, resp.text
    assert resp.json()["event_count"] == 1


# --- Criterio 1: limite por empresa y hora (429) ---


def test_undecima_difusion_de_la_hora_responde_429(client, db, world, redis_counter):
    """#98 criterio 1: la difusion 11 de la misma empresa dentro de la hora responde 429 y no crea evento."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    for _ in range(MAX_PER_HOUR):
        assert client.post(_url(company.id), json=_payload([str(world["worker"].id)])).status_code == 202

    resp = client.post(_url(company.id), json=_payload([str(world["worker"].id)]))

    assert resp.status_code == 429, resp.text
    assert len(_broadcast_events(db)) == MAX_PER_HOUR


def test_limite_no_afecta_a_otra_empresa(client, db, world, redis_counter):
    """#98 criterio 1 / ADR-0004: agotado el limite de la empresa Norte, la empresa Sur sigue difundiendo."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    for _ in range(MAX_PER_HOUR):
        client.post(_url(company.id), json=_payload([str(world["worker"].id)]))
    assert client.post(_url(company.id), json=_payload([str(world["worker"].id)])).status_code == 429

    other = world["other"]
    as_user(client, world["other_manager"], other, claims=MANAGER_CLAIMS)
    resp = client.post(_url(other.id), json=_payload([str(world["other_member"].id)]))

    assert resp.status_code == 202, resp.text


def test_redis_caido_permite_la_difusion(client, db, world, monkeypatch):
    """#98 criterio 1: si Redis no responde (None) el limite no bloquea: la difusion 11 tambien responde 202."""
    monkeypatch.setattr(redis_config.redis_manager, "incr_with_expire", lambda key, ttl: None)
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    codes = [
        client.post(_url(company.id), json=_payload([str(world["worker"].id)])).status_code
        for _ in range(MAX_PER_HOUR + 1)
    ]

    assert codes == [202] * (MAX_PER_HOUR + 1)


# --- Criterio 1: validacion de url, title y body (422) ---


@pytest.mark.parametrize(
    "url",
    ["https://otro-sitio.example/x", "//otro-sitio.example"],
    ids=["absoluta_https", "protocolo_relativo"],
)
def test_url_no_relativa_responde_422_y_no_envia(client, db, world, queue_calls, url):
    """#98 criterio 1 / seccion 5: url absoluta o de otro origen responde 422 y no se crea nada."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all", url=url))

    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []


def test_url_relativa_se_guarda_en_el_evento(client, db, world):
    """#98 criterio 1: una ruta relativa del propio origen se acepta y queda en el evento."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload([str(world["worker"].id)], url="/manager/notifications"))

    assert resp.status_code == 202, resp.text
    assert [e.url for e in _broadcast_events(db)] == ["/manager/notifications"]


def test_url_por_defecto_es_ruta_relativa(client, db, world):
    """#98 criterio 1: sin url, el evento usa una ruta fija relativa al propio origen."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload([str(world["worker"].id)]))

    assert resp.status_code == 202, resp.text
    event = _broadcast_events(db)[0]
    assert event.url.startswith("/")
    assert not event.url.startswith("//")
    assert "://" not in event.url


@pytest.mark.parametrize(
    "overrides",
    [{"title": "t" * 81}, {"body": "b" * 241}],
    ids=["titulo_81", "cuerpo_241"],
)
def test_titulo_o_cuerpo_por_encima_del_maximo_responde_422(client, db, world, queue_calls, overrides):
    """#98 criterio 1: title admite 80 caracteres y body 240; por encima responde 422 y no envia."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all", **overrides))

    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []
    assert queue_calls == []


def test_titulo_y_cuerpo_en_el_maximo_se_aceptan(client, db, world):
    """#98 criterio 1: title de 80 y body de 240 caracteres (limite exacto) responden 202."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(
        _url(company.id),
        json=_payload([str(world["worker"].id)], title="t" * 80, body="b" * 240),
    )

    assert resp.status_code == 202, resp.text


# --- Criterio 2: auditoria sin texto (R-AUD-01) ---


def test_difusion_deja_auditoria_con_actor_empresa_y_numero_sin_texto(client, db, world):
    """#98 criterio 2 / R-AUD-01: tras una difusion hay un registro notification.broadcast con actor, company_id y
    numero de destinatarios; el titulo y el cuerpo no aparecen en el registro.

    La clave que guarda el numero no esta fijada en la issue: se comprueba que el valor aparece en new_value o
    extra_data.
    """
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)
    payload = _payload("all")

    resp = client.post(_url(company.id), json=payload)

    assert resp.status_code == 202, resp.text
    rows = _audit_rows(db, company.id)
    assert len(rows) == 1
    row = rows[0]
    assert row.actor_user_id == world["manager"].id
    assert str(row.company_id) == str(company.id)
    recipients = resp.json()["event_count"]
    stored_values = list((row.new_value or {}).values()) + list((row.extra_data or {}).values())
    assert recipients in stored_values
    serialized = json.dumps({"new": row.new_value, "extra": row.extra_data, "reason": row.reason}, default=str)
    assert payload["title"] not in serialized
    assert payload["body"] not in serialized


def test_difusion_rechazada_no_deja_auditoria(client, db, world):
    """#98 criterio 2: una difusion rechazada (422) no genera registro notification.broadcast."""
    company = world["company"]
    as_user(client, world["manager"], company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company.id), json=_payload([str(world["inactive"].id)]))

    assert resp.status_code == 422, resp.text
    assert _audit_rows(db, company.id) == []


def test_todos_sin_destinatarios_activos_responde_422_sin_consumir_cupo(client, db, world, redis_counter, queue_calls):
    """#98 criterio 1: "all" en una empresa sin miembros activos responde 422 (no 202 con 0) y no consume cupo."""
    company = make_company(db, name="Escuela Sin Miembros")
    _subscribe_push(db, company)
    as_user(client, world["pa"], claims=PA_CLAIMS)

    resp = client.post(_url(company.id), json=_payload("all"))

    assert resp.status_code == 422, resp.text
    assert _broadcast_events(db) == []
    assert _audit_rows(db, company.id) == []
    assert queue_calls == []
    assert redis_counter == {}
