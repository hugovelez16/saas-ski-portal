"""Avisos de turno (issue #97, F2 push) enganchados a la API v2 de turnos.

POST /v2/work-logs, POST /v2/work-logs/bulk, PUT /v2/work-logs/{id} y DELETE /v2/work-logs/{id} crean eventos
en `notification_events` (kinds work_log_assigned, work_log_changed, work_log_cancelled) tras el caso de uso del turno.

La cola de despacho se sustituye por un doble que registra los ids encolados: en estos tests no se envia nada
y no se abre ninguna sesion de despacho. El encolado real (no bloqueante) se prueba en test_notification_dispatch.py.

Reglas: #97 (criterios 1 y 6 de la issue), R-ACC-19 (empresa suspendida: solo el PA escribe), R-ACC-47 (en modo
"ver como" no hay avisos), ADR-0004 (aislamiento multiempresa: company_id del evento = company_id del turno),
T1 (el usuario del turno debe ser miembro activo de la empresa del turno).
"""

import re
import uuid

import models
import pytest
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue

from tests.factories import as_user, make_company, make_member, make_user, make_work_log

MANAGER_CLAIMS = {"role": "manager"}
VIEW_AS_MANAGER = {"view_as": "manager"}
PA_CLAIMS = {"is_admin": True}
DEFAULT_RATES = {
    "particular": {"base_rate": 20.0, "tax_overrides": {}},
}
KIND_ASSIGNED = "work_log_assigned"
KIND_CHANGED = "work_log_changed"
KIND_CANCELLED = "work_log_cancelled"
PRIVATE_DESCRIPTION = "texto-confidencial-7f3a"


@pytest.fixture(autouse=True)
def queue_calls(monkeypatch):
    """Sustituye el encolado por un registro en memoria: ningun test despacha notificaciones."""
    calls: list[list[str]] = []

    def _record(self, event_ids):
        calls.append(list(event_ids))

    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", _record)
    return calls


# --- Helpers ---


def _definitions():
    return {
        "particular": {"unit": "hours", "label": "Particular", "fields": []},
    }


PUSH_CODE = "push_notifications"


def _push_module(db) -> models.AppModule:
    """Modulo push_notifications del catalogo (alta por migracion en PostgreSQL; aqui se crea si falta)."""
    module = db.query(models.AppModule).filter_by(code_name=PUSH_CODE).first()
    if module is None:
        module = models.AppModule(code_name=PUSH_CODE, name="Notificaciones push", is_active=True)
        db.add(module)
        db.commit()
        db.refresh(module)
    return module


def _subscribe_push(db, company) -> None:
    """Suscripcion activa de la empresa al modulo push_notifications (#98, R-ACC-24)."""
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


def _company(db, *, is_managed: bool = True, is_active: bool = True, push: bool = True):
    company = make_company(
        db, worklog_definitions=_definitions(), is_managed=is_managed, is_active=is_active
    )
    if push:
        _subscribe_push(db, company)
    return company


def _member(db, company, *, role="worker"):
    user = make_user(db)
    make_member(db, user, company, role=role, rates_config=DEFAULT_RATES, is_gross=False)
    return user


def _enable_automatic(db, company, templates: dict | None = None):
    """Empresa con modo automatico (sin fila de ajustes el modo es manual y no se generan avisos)."""
    db.add(
        models.CompanyNotificationSettings(
            company_id=company.id,
            mode="automatico",
            email_fallback=False,
            templates=templates or {},
        )
    )
    db.commit()


def _body(user, company, **extra):
    """Turno calculado por tarifa, 10:00-11:00 del 2026-01-10."""
    body = {
        "type": "particular",
        "start_date": "2026-01-10",
        "end_date": "2026-01-10",
        "start_time": "10:00:00",
        "end_time": "11:00:00",
        "user_id": str(user.id),
        "company_id": str(company.id),
    }
    body.update(extra)
    return body


def _bulk_body(company, users):
    body = _body(users[0], company)
    body.pop("user_id")
    body["user_ids"] = [str(u.id) for u in users]
    return body


def _events(db):
    db.expire_all()
    return db.query(models.NotificationEvent).all()


def _turns(db, user):
    db.expire_all()
    return db.query(models.WorkLog).filter(models.WorkLog.user_id == user.id).all()


# --- Alta de turno (#97 criterio 1) ---


def test_manager_crea_turno_para_worker_genera_work_log_assigned(client, db, queue_calls):
    """#97: manager crea un turno para un worker y se genera un evento work_log_assigned para ese worker."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    events = _events(db)
    assert len(events) == 1
    event = events[0]
    assert event.kind == KIND_ASSIGNED
    assert str(event.target_user_id) == str(worker.id)
    assert str(event.company_id) == str(company.id)
    assert event.status == "pendiente"
    assert queue_calls == [[str(event.id)]]


def test_alta_bulk_genera_un_evento_por_usuario(client, db, queue_calls):
    """#97: el alta masiva crea un evento work_log_assigned por cada usuario de user_ids."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    workers = [_member(db, company) for _ in range(3)]
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs/bulk", json=_bulk_body(company, workers))

    assert resp.status_code == 201, resp.text
    events = _events(db)
    assert len(events) == len(workers)
    assert {e.kind for e in events} == {KIND_ASSIGNED}
    assert {str(e.target_user_id) for e in events} == {str(w.id) for w in workers}
    assert all(str(e.company_id) == str(company.id) for e in events)


def test_worker_autonomo_sobre_su_propio_turno_no_genera_evento(client, db):
    """#97: un worker en empresa autonoma que registra su propio turno no se avisa a si mismo (omite actor == destino)."""
    company = _company(db, is_managed=False)
    _enable_automatic(db, company)
    worker = _member(db, company)
    as_user(client, worker, company)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    assert _events(db) == []


def test_worker_en_empresa_gestionada_no_puede_crear_y_no_genera_evento(client, db):
    """#97 / R-ACC-19 consistencia: el worker de una empresa gestionada no escribe turnos; no hay aviso."""
    company = _company(db, is_managed=True)
    _enable_automatic(db, company)
    worker = _member(db, company)
    as_user(client, worker, company)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 403, resp.text
    assert _events(db) == []


def test_sin_autenticacion_no_crea_turno_ni_evento(client, db):
    """#97: sin token la peticion responde 401 y no deja ni turno ni evento."""
    company = _company(db)
    _enable_automatic(db, company)
    worker = _member(db, company)
    client.cookies.clear()

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 401, resp.text
    assert _turns(db, worker) == []
    assert _events(db) == []


def test_manager_con_miembro_de_otra_empresa_falla_igual_y_sin_evento(client, db):
    """#97 / T1 / ADR-0004: un manager de la empresa A no crea turnos para un miembro de la empresa B.

    La respuesta es la de hoy (cualquier 4xx) y no se genera evento ni para el miembro ajeno ni en la empresa A.
    """
    company_a = _company(db)
    company_b = _company(db)
    _enable_automatic(db, company_a)
    _enable_automatic(db, company_b)
    manager_a = _member(db, company_a, role="manager")
    worker_b = _member(db, company_b)
    as_user(client, manager_a, company_a, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker_b, company_a))

    assert 400 <= resp.status_code < 500, resp.text
    assert _turns(db, worker_b) == []
    assert _events(db) == []


def test_empresa_suspendida_manager_no_genera_evento(client, db):
    """#97 / R-ACC-19: en empresa suspendida el manager no genera avisos."""
    company = _company(db, is_active=False)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    client.post("/v2/work-logs", json=_body(worker, company))

    assert _events(db) == []


def test_empresa_suspendida_pa_si_genera_evento(client, db):
    """#97 / R-ACC-19: la suspension no bloquea al PA, y su accion sobre una empresa suspendida si avisa."""
    company = _company(db, is_active=False)
    _enable_automatic(db, company)
    pa = make_user(db, role="admin")
    worker = _member(db, company)
    as_user(client, pa, claims=PA_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    events = _events(db)
    assert len(events) == 1
    assert events[0].kind == KIND_ASSIGNED


def test_ver_como_no_genera_evento(client, db):
    """#97 / R-ACC-47: en modo "ver como" no se generan avisos (la accion no es del usuario real)."""
    company = _company(db)
    _enable_automatic(db, company)
    pa = make_user(db, role="admin")
    worker = _member(db, company)
    as_user(client, pa, company, claims=VIEW_AS_MANAGER)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code < 500, resp.text
    assert _events(db) == []


def test_modo_manual_no_genera_evento(client, db):
    """#97 (4): sin ajustes automaticos (modo manual por defecto) el turno se crea y no hay aviso."""
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    assert _events(db) == []


def test_encolado_que_falla_no_cambia_la_respuesta_ni_el_turno(client, db, monkeypatch):
    """#97: si el encolado lanza excepcion, el turno se guarda y la respuesta es la misma (201 con el turno)."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    def _broken_enqueue(self, event_ids):
        raise RuntimeError("cola no disponible")

    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", _broken_enqueue)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["warnings"] == []
    assert len(_turns(db, worker)) == 1


def test_texto_del_aviso_no_contiene_importes_tarifas_ni_datos_personales(client, db):
    """#97 (texto): el aviso usa solo la plantilla con empresa, tipo y fechas; sin importes, tarifas, personas ni descripcion."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(
        "/v2/work-logs", json=_body(worker, company, description=PRIVATE_DESCRIPTION)
    )

    assert resp.status_code == 201, resp.text
    event = _events(db)[0]
    text = f"{event.title} {event.body}"
    assert "€" not in text
    assert not re.search(r"\d+[.,]\d{2}", text)
    assert not re.search(r"importe|tarifa|euro", text, re.IGNORECASE)
    assert PRIVATE_DESCRIPTION not in text
    assert worker.email not in text
    assert event.url.startswith("/")
    assert "http" not in event.url


def test_plantilla_personalizada_de_la_empresa_se_usa_en_el_aviso(client, db):
    """#97 (5): el aviso se renderiza con la plantilla de la empresa para su kind, sustituyendo {empresa}."""
    company = _company(db)
    _enable_automatic(
        db,
        company,
        templates={KIND_ASSIGNED: {"title": "Aviso {empresa}", "body": "Nuevo turno"}},
    )
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post("/v2/work-logs", json=_body(worker, company))

    assert resp.status_code == 201, resp.text
    assert _events(db)[0].title == f"Aviso {company.name}"


def _act_create(client, db, company, manager, worker):
    return client.post("/v2/work-logs", json=_body(worker, company))


def _act_bulk(client, db, company, manager, worker):
    return client.post("/v2/work-logs/bulk", json=_bulk_body(company, [worker]))


def _act_update(client, db, company, manager, worker):
    log = make_work_log(db, worker, company)
    return client.put(f"/v2/work-logs/{log.id}", json={"start_time": "12:00:00", "end_time": "13:00:00"})


def _act_delete(client, db, company, manager, worker):
    log = make_work_log(db, worker, company)
    return client.delete(f"/v2/work-logs/{log.id}")


@pytest.mark.parametrize(
    ("action", "expected_status"),
    [(_act_create, 201), (_act_bulk, 201), (_act_update, 200), (_act_delete, 200)],
    ids=["alta", "alta_masiva", "edicion", "borrado"],
)
def test_sin_modulo_push_no_se_genera_ningun_evento_de_turno(client, db, queue_calls, action, expected_status):
    """#98 criterio 3 / R-ACC-24: sin el modulo push_notifications activo en la empresa, ninguna accion sobre turnos
    (alta, alta masiva, edicion o borrado) genera evento ni encola aviso. El turno se guarda igual."""
    company = _company(db, push=False)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = action(client, db, company, manager, worker)

    assert resp.status_code == expected_status, resp.text
    assert _events(db) == []
    assert queue_calls == []


# --- Edicion y borrado (#97 criterio 1) ---


def test_editar_turno_genera_work_log_changed_para_su_worker(client, db):
    """#97: editar un turno ajeno genera work_log_changed dirigido al worker propietario."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log = make_work_log(db, worker, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.put(f"/v2/work-logs/{log.id}", json={"start_time": "12:00:00", "end_time": "13:00:00"})

    assert resp.status_code == 200, resp.text
    events = _events(db)
    assert len(events) == 1
    assert events[0].kind == KIND_CHANGED
    assert str(events[0].target_user_id) == str(worker.id)
    assert str(events[0].company_id) == str(company.id)


def test_borrar_turno_genera_work_log_cancelled_antes_de_borrar(client, db):
    """#97: borrar un turno genera work_log_cancelled dirigido al worker; el turno ya no existe."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log = make_work_log(db, worker, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.delete(f"/v2/work-logs/{log.id}")

    assert resp.status_code == 200, resp.text
    events = _events(db)
    assert len(events) == 1
    assert events[0].kind == KIND_CANCELLED
    assert str(events[0].target_user_id) == str(worker.id)
    assert str(events[0].company_id) == str(company.id)
    assert _turns(db, worker) == []


def test_editar_turno_de_otra_empresa_no_genera_evento(client, db):
    """#97 / ADR-0004: un manager de la empresa A no edita turnos de la empresa B; la respuesta es la de hoy y no hay aviso."""
    company_a = _company(db)
    company_b = _company(db)
    _enable_automatic(db, company_b)
    manager_a = _member(db, company_a, role="manager")
    worker_b = _member(db, company_b)
    log = make_work_log(db, worker_b, company_b)
    as_user(client, manager_a, company_a, claims=MANAGER_CLAIMS)

    resp = client.put(f"/v2/work-logs/{log.id}", json={"start_time": "12:00:00", "end_time": "13:00:00"})

    assert 400 <= resp.status_code < 500, resp.text
    assert _events(db) == []


def test_borrar_turno_de_otra_empresa_no_genera_evento(client, db):
    """#97 / ADR-0004: borrar un turno ajeno no deja aviso ni borra el turno."""
    company_a = _company(db)
    company_b = _company(db)
    _enable_automatic(db, company_b)
    manager_a = _member(db, company_a, role="manager")
    worker_b = _member(db, company_b)
    log = make_work_log(db, worker_b, company_b)
    as_user(client, manager_a, company_a, claims=MANAGER_CLAIMS)

    resp = client.delete(f"/v2/work-logs/{log.id}")

    assert 400 <= resp.status_code < 500, resp.text
    assert _events(db) == []
    assert _turns(db, worker_b) != []


def test_turno_inexistente_responde_404_o_403_sin_evento(client, db):
    """#97 / anti-enumeracion [P-5]: un turno inexistente responde como hoy (403 para no PA) y no hay aviso."""
    company = _company(db)
    _enable_automatic(db, company)
    manager = _member(db, company, role="manager")
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.delete(f"/v2/work-logs/{uuid.uuid4()}")

    assert resp.status_code in (403, 404), resp.text
    assert _events(db) == []
