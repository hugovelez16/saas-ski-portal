"""Avisos operativos del sistema para el PA (issue #471).

Reglas (#471): bucle de avisos (3 ciclos fallidos seguidos), Redis (2 pings fallidos seguidos), fallos push por
empresa (>=10, o >=5 con ratio >=30% en 60 min), cola acumulada (>=20 con 10 min, o >=5 con mas de 15 min),
correo de verificacion fallido. Cooldown de 30 min en BD (60 min por empresa, en memoria). Los avisos tienen
company_id NULL y nunca llevan el nombre de una empresa.
"""

import asyncio
import importlib.util
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import database
import models
import pytest
import redis_config
from src.push.domain.admin_notification_policy import build_admin_payload
from src.push.infrastructure import background_tasks_queue
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository

from tests.conftest import TestingSession
from tests.factories import make_company, make_user

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)

LOOP = "pa_push_loop_failing"
REDIS = "pa_redis_unavailable"
COMPANY = "pa_company_push_failures"
BACKLOG = "pa_notification_queue_backlog"
VERIFICATION = "pa_verification_email_failed"

_MODULE = "src.push.infrastructure.operational_alerts"


def _minutes(value: float) -> timedelta:
    return timedelta(minutes=value)


def _alerts():
    from src.push.infrastructure import operational_alerts

    return operational_alerts


def _triggers():
    from src.push.infrastructure import operational_alert_triggers

    return operational_alert_triggers


def _reset_state() -> None:
    if importlib.util.find_spec(_MODULE) is not None:
        _alerts().reset_operational_alert_state()


@pytest.fixture(autouse=True)
def _clean_state():
    _reset_state()
    yield
    _reset_state()


@pytest.fixture(autouse=True)
def _sessions(db, monkeypatch):
    """Cada SessionLocal() abre una sesion sobre la misma BD de test (con PostgreSQL, la misma transaccion)."""
    bind = db.get_bind()
    monkeypatch.setattr(
        database, "SessionLocal", lambda: TestingSession(bind=bind, join_transaction_mode="create_savepoint")
    )


@pytest.fixture
def admin(db):
    return make_user(db, role="admin")


@pytest.fixture
def dispatched(monkeypatch) -> list[str]:
    """Captura los ids que se mandan despachar; no se envia nada."""
    captured: list[str] = []

    async def _capture(event_ids):
        captured.extend(str(event_id) for event_id in event_ids)

    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _capture)
    return captured


def _rows(db, kind: str) -> list:
    db.expire_all()
    return (
        db.query(models.NotificationEvent)
        .filter(models.NotificationEvent.kind == kind, models.NotificationEvent.company_id.is_(None))
        .all()
    )


def _ids(rows) -> list[str]:
    return sorted(str(row.id) for row in rows)


def _add_events(
    db,
    company,
    user,
    n: int,
    *,
    status: str,
    created_at: datetime,
    deliver_after: datetime | None = None,
    kind: str = "work_log_assigned",
) -> None:
    for _ in range(n):
        db.add(
            models.NotificationEvent(
                company_id=company.id if company is not None else None,
                kind=kind,
                target_user_id=user.id,
                title="Nuevo turno",
                body="Tienes un turno",
                url="/list",
                status=status,
                created_at=created_at,
                deliver_after=deliver_after,
            )
        )
    db.commit()


async def _evaluate(now: datetime = NOW, *, cycle_failed: bool = False) -> list[str]:
    return await _alerts().evaluate_operational_alerts(cycle_failed=cycle_failed, now=now)


async def _fail_cycles(times: int, now: datetime = NOW) -> list[str]:
    created: list[str] = []
    for _ in range(times):
        created.extend(await _evaluate(now, cycle_failed=True))
    return created


def _redis_down(monkeypatch) -> None:
    monkeypatch.setattr(redis_config.redis_manager, "ping", lambda: False)


def _redis_up(monkeypatch) -> None:
    monkeypatch.setattr(redis_config.redis_manager, "ping", lambda: True)


def _assert_payload(row, kind: str, count: int | None = None) -> None:
    payload = build_admin_payload(kind, count)
    assert (row.title, row.body, row.url) == (payload["title"], payload["body"], payload["url"])


# --- Politica de umbrales ---


@pytest.mark.parametrize(
    ("sent", "failed", "expected"),
    [
        (0, 0, False),
        (0, 4, False),
        (0, 5, True),
        (11, 5, True),
        (12, 5, False),
        (14, 6, True),
        (100, 9, False),
        (1000, 10, True),
    ],
)
def test_umbral_de_fallos_push_por_empresa(sent, failed, expected):
    """#471: failed >= 10, o failed >= 5 y failed/(sent+failed) >= 0.30."""
    from src.push.domain.admin_notification_policy import company_push_failures_exceeded

    assert company_push_failures_exceeded(sent, failed) is expected


@pytest.mark.parametrize(
    ("overdue", "severely", "expected"),
    [(0, 0, False), (19, 4, False), (20, 0, True), (5, 5, True), (4, 4, False), (19, 0, False)],
)
def test_umbral_de_cola_acumulada(overdue, severely, expected):
    """#471: overdue >= 20 o severely_overdue >= 5."""
    from src.push.domain.admin_notification_policy import queue_backlog_exceeded

    assert queue_backlog_exceeded(overdue, severely) is expected


# --- (a) Bucle ---


async def test_dos_ciclos_fallidos_no_avisan_y_el_tercero_si(db, admin, dispatched):
    """#471 bucle: 3 ciclos consecutivos; el aviso se crea pendiente, sin empresa y sin despachar."""
    assert await _fail_cycles(2) == []
    assert _rows(db, LOOP) == []

    created = await _evaluate(cycle_failed=True)

    rows = _rows(db, LOOP)
    assert len(rows) == 1
    assert created == _ids(rows)
    assert str(rows[0].target_user_id) == str(admin.id)
    assert rows[0].status == "pendiente"
    _assert_payload(rows[0], LOOP)
    assert dispatched == []


async def test_un_ciclo_bueno_reinicia_el_contador_del_bucle(db, admin):
    """#471 bucle: solo cuentan fallos consecutivos."""
    await _fail_cycles(2)
    await _evaluate(cycle_failed=False)
    await _fail_cycles(2)

    assert _rows(db, LOOP) == []

    await _fail_cycles(1)
    assert len(_rows(db, LOOP)) == 1


@pytest.mark.parametrize("redis_broken", [False, True])
async def test_cooldown_del_bucle_en_bd_sobrevive_al_reinicio_y_a_redis_caido(db, admin, fake_redis, redis_broken):
    """#471: cooldown de 30 min consultando el ultimo evento en BD."""
    fake_redis.raise_errors = redis_broken
    await _fail_cycles(3)
    assert len(_rows(db, LOOP)) == 1
    await _fail_cycles(1)
    assert len(_rows(db, LOOP)) == 1

    _reset_state()
    await _fail_cycles(3, NOW + _minutes(29))
    assert len(_rows(db, LOOP)) == 1

    _reset_state()
    await _fail_cycles(3, NOW + _minutes(31))
    assert len(_rows(db, LOOP)) == 2


# --- (b) Redis ---


async def test_redis_avisa_al_segundo_ping_fallido(db, admin, monkeypatch):
    """#471 Redis: 2 llamadas consecutivas con ping False."""
    _redis_down(monkeypatch)

    assert await _evaluate() == []
    assert _rows(db, REDIS) == []

    created = await _evaluate(NOW + _minutes(1))

    rows = _rows(db, REDIS)
    assert len(rows) == 1
    assert created == _ids(rows)
    _assert_payload(rows[0], REDIS)


async def test_un_ping_bueno_reinicia_el_contador_de_redis(db, admin, monkeypatch):
    """#471 Redis: solo cuentan fallos consecutivos."""
    _redis_down(monkeypatch)
    await _evaluate()
    _redis_up(monkeypatch)
    await _evaluate()
    _redis_down(monkeypatch)
    await _evaluate()

    assert _rows(db, REDIS) == []


async def test_cooldown_de_redis_en_bd(db, admin, monkeypatch):
    """#471 Redis: 30 min entre avisos aunque se limpie el estado en memoria."""
    _redis_down(monkeypatch)
    await _evaluate()
    await _evaluate()
    _reset_state()
    await _evaluate(NOW + _minutes(29))
    await _evaluate(NOW + _minutes(29))
    assert len(_rows(db, REDIS)) == 1

    await _evaluate(NOW + _minutes(31))
    await _evaluate(NOW + _minutes(31))
    assert len(_rows(db, REDIS)) == 2


# --- (c) Fallos por empresa ---


def _company_failures(db, user, company, *, sent=0, failed=0, discarded=0, at=NOW - timedelta(minutes=5)):
    for status, n in (("enviado", sent), ("fallido", failed), ("descartado", discarded)):
        _add_events(db, company, user, n, status=status, created_at=at)


@pytest.mark.parametrize(
    ("sent", "failed", "discarded", "alerts"),
    [
        (0, 4, 0, False),
        (0, 5, 0, True),
        (11, 5, 0, True),
        (12, 5, 0, False),
        (100, 9, 0, False),
        (100, 10, 0, True),
        (0, 4, 20, False),
        (0, 5, 100, True),
    ],
)
async def test_fallos_por_empresa_segun_umbral(db, admin, sent, failed, discarded, alerts):
    """#471 fallos por empresa: umbrales; 'descartado' (404/410) no cuenta."""
    company = make_company(db, name=f"Escuela {secrets.token_hex(4)}")
    _company_failures(db, make_user(db), company, sent=sent, failed=failed, discarded=discarded)

    created = await _evaluate()

    rows = _rows(db, COMPANY)
    assert created == _ids(rows)
    assert len(rows) == (1 if alerts else 0)
    if alerts:
        _assert_payload(rows[0], COMPANY, failed)
        assert company.name not in rows[0].title + rows[0].body


async def test_fallos_de_mas_de_60_minutos_y_de_plataforma_no_cuentan(db, admin):
    """#471: solo eventos con empresa creados en los ultimos 60 min."""
    user = make_user(db)
    company = make_company(db)
    _company_failures(db, user, company, failed=20, at=NOW - _minutes(61))
    _add_events(db, None, user, 20, status="fallido", created_at=NOW - _minutes(5), kind=VERIFICATION)

    await _evaluate()

    assert _rows(db, COMPANY) == []


async def test_los_fallos_de_empresas_distintas_no_se_suman(db, admin):
    """#471: aislamiento entre empresas."""
    user = make_user(db)
    _company_failures(db, user, make_company(db), failed=4)
    _company_failures(db, user, make_company(db), failed=4)

    await _evaluate()

    assert _rows(db, COMPANY) == []


async def test_cooldown_de_fallos_es_por_empresa_y_de_60_minutos(db, admin):
    """#471: cooldown de 60 min por empresa; el de una no bloquea a otra."""
    user = make_user(db)
    company_a, company_b = make_company(db), make_company(db)
    _company_failures(db, user, company_a, failed=10)
    await _evaluate()
    assert len(_rows(db, COMPANY)) == 1

    _company_failures(db, user, company_b, failed=11, at=NOW + _minutes(5))
    await _evaluate(NOW + _minutes(10))

    rows = _rows(db, COMPANY)
    assert sorted(row.body for row in rows) == sorted(build_admin_payload(COMPANY, n)["body"] for n in (10, 11))

    _company_failures(db, user, company_a, failed=12, at=NOW + _minutes(60))
    await _evaluate(NOW + _minutes(61))

    assert build_admin_payload(COMPANY, 12)["body"] in [row.body for row in _rows(db, COMPANY)]
    assert len(_rows(db, COMPANY)) == 3


async def test_los_fallos_por_empresa_se_evaluan_como_mucho_cada_5_minutos(db, admin):
    """#471: la consulta por empresa no se repite antes de 5 min segun `now`."""
    await _evaluate()
    _company_failures(db, make_user(db), make_company(db), failed=10, at=NOW + _minutes(1))

    await _evaluate(NOW + _minutes(4))
    assert _rows(db, COMPANY) == []

    await _evaluate(NOW + _minutes(6))
    assert len(_rows(db, COMPANY)) == 1


# --- (d) Cola acumulada ---


def _pending(db, user, company, n, *, age: float, deliver_after: datetime | None = None, status="pendiente"):
    _add_events(db, company, user, n, status=status, created_at=NOW - _minutes(age), deliver_after=deliver_after)


@pytest.mark.parametrize(
    ("n", "age", "alerts"),
    [
        (19, 11, False),
        (20, 11, True),
        (20, 10, True),
        (20, 9, False),
        (4, 16, False),
        (5, 16, True),
        (5, 15, False),
    ],
)
async def test_cola_acumulada_segun_umbral(db, admin, n, age, alerts):
    """#471 cola: >=20 con 10 min o mas, o >=5 con mas de 15 min."""
    _pending(db, make_user(db), make_company(db), n, age=age)

    created = await _evaluate()

    rows = _rows(db, BACKLOG)
    assert created == _ids(rows)
    assert len(rows) == (1 if alerts else 0)
    if alerts:
        _assert_payload(rows[0], BACKLOG, n)


@pytest.mark.parametrize("deliver_offset", [60, -5])
async def test_cola_usa_deliver_after_antes_que_created_at(db, admin, deliver_offset):
    """#471 cola: COALESCE(deliver_after, created_at); un aplazado a futuro o recien vencido no cuenta."""
    _pending(db, make_user(db), make_company(db), 30, age=120, deliver_after=NOW + _minutes(deliver_offset))

    await _evaluate()

    assert _rows(db, BACKLOG) == []


@pytest.mark.parametrize("status", ["enviado", "fallido", "descartado"])
async def test_cola_solo_cuenta_pendientes(db, admin, status):
    """#471 cola: solo avisos pendientes."""
    _pending(db, make_user(db), make_company(db), 30, age=120, status=status)

    await _evaluate()

    assert _rows(db, BACKLOG) == []


async def test_cooldown_de_cola_en_bd(db, admin):
    """#471 cola: 30 min entre avisos aunque se limpie el estado en memoria."""
    _pending(db, make_user(db), make_company(db), 20, age=30)
    await _evaluate()
    _reset_state()
    await _evaluate(NOW + _minutes(29))
    assert len(_rows(db, BACKLOG)) == 1

    await _evaluate(NOW + _minutes(31))
    assert len(_rows(db, BACKLOG)) == 2


# --- Destinatarios y fallos ---


async def test_un_aviso_por_cada_pa_activo(db):
    """#471: un evento por administrador de plataforma activo."""
    admins = [make_user(db, role="admin"), make_user(db, role="admin")]
    make_user(db, role="admin", is_active=False)
    make_user(db)

    created = await _fail_cycles(3)

    rows = _rows(db, LOOP)
    assert sorted(created) == _ids(rows)
    assert sorted(str(row.target_user_id) for row in rows) == sorted(str(a.id) for a in admins)


async def test_sin_pa_activos_no_inserta_nada(db, monkeypatch):
    """#471: sin users.role='admin' activos no se crea ningun evento."""
    make_user(db, role="admin", is_active=False)
    _pending(db, make_user(db), make_company(db), 20, age=30)
    _redis_down(monkeypatch)

    assert await _fail_cycles(3) == []
    assert db.query(models.NotificationEvent).filter(models.NotificationEvent.company_id.is_(None)).count() == 0


async def test_evaluar_nunca_lanza_si_falla_la_sesion(admin, monkeypatch):
    """#471: un fallo de BD devuelve lista vacia."""

    def _broken():
        raise RuntimeError("sin BD")

    monkeypatch.setattr(database, "SessionLocal", _broken)

    assert await _fail_cycles(3) == []


# --- Disparadores inmediatos ---


async def _settle(condition=lambda: False, seconds: float = 0.2) -> None:
    """Cede el bucle de eventos hasta que se cumpla la condicion o venza el plazo."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + seconds
    while not condition() and loop.time() < deadline:
        await asyncio.sleep(0.01)


def _seed_alert(db, admin, kind: str, *, minutes_ago: int) -> None:
    _add_events(
        db,
        None,
        admin,
        1,
        status="enviado",
        created_at=datetime.now(UTC) - _minutes(minutes_ago),
        kind=kind,
    )


async def _fire(trigger: str) -> None:
    if trigger == VERIFICATION:
        await _triggers().alert_verification_email_failed()
    else:
        _triggers().schedule_redis_down_alert()


@pytest.mark.parametrize("kind", [VERIFICATION, REDIS])
async def test_disparador_crea_y_despacha_el_aviso(db, admin, dispatched, kind):
    """#471: aviso inmediato despachado en segundo plano."""
    await _fire(kind)
    await _settle(lambda: bool(dispatched), 1.0)

    rows = _rows(db, kind)
    assert len(rows) == 1
    assert sorted(dispatched) == _ids(rows)
    _assert_payload(rows[0], kind)


@pytest.mark.parametrize("kind", [VERIFICATION, REDIS])
@pytest.mark.parametrize(("minutes_ago", "created"), [(29, False), (31, True)])
async def test_disparador_respeta_el_cooldown_de_30_minutos(db, admin, dispatched, kind, minutes_ago, created):
    """#471: cooldown en BD, tambien con Redis caido."""
    _seed_alert(db, admin, kind, minutes_ago=minutes_ago)

    await _fire(kind)
    await _settle(lambda: bool(dispatched))

    assert len(_rows(db, kind)) == (2 if created else 1)
    assert len(dispatched) == (1 if created else 0)


@pytest.mark.parametrize("kind", [VERIFICATION, REDIS])
async def test_disparador_no_lanza_si_falla_la_sesion(admin, dispatched, monkeypatch, kind):
    """#471: un fallo de BD no se propaga al flujo que dispara el aviso."""

    def _broken():
        raise RuntimeError("sin BD")

    monkeypatch.setattr(database, "SessionLocal", _broken)

    await _fire(kind)
    await _settle()

    assert dispatched == []


def test_alerta_de_redis_sin_bucle_de_eventos_no_hace_nada(db, admin):
    """#471: fuera de un event loop no crea ni lanza."""
    assert _triggers().schedule_redis_down_alert() is None
    assert _rows(db, REDIS) == []


# --- Job periodico ---


def _break_due_query(monkeypatch) -> None:
    async def _boom(self, now, limit):
        raise RuntimeError("consulta rota")

    monkeypatch.setattr(SqlAlchemyNotificationEventRepository, "list_due_pending_ids", _boom)


def _break_reminders(monkeypatch) -> None:
    async def _boom(self):
        raise RuntimeError("generacion rota")

    monkeypatch.setattr(background_tasks_queue.GenerateWorkLogRemindersUseCase, "execute", _boom)


@pytest.mark.parametrize("break_step", [_break_due_query, _break_reminders])
async def test_job_despacha_el_aviso_del_bucle_al_tercer_ciclo_fallido(db, admin, dispatched, monkeypatch, break_step):
    """#471: el job informa cycle_failed y despacha directamente los avisos creados."""
    break_step(monkeypatch)

    for _ in range(2):
        await background_tasks_queue.process_pending_notifications_job()
    assert _rows(db, LOOP) == []
    assert dispatched == []

    await background_tasks_queue.process_pending_notifications_job()

    rows = _rows(db, LOOP)
    assert len(rows) == 1
    assert dispatched == _ids(rows)


async def test_job_con_ciclo_bueno_reinicia_el_contador(db, admin, dispatched, monkeypatch):
    """#471: dos fallos, un ciclo bueno y dos fallos no avisan."""
    for broken in (True, True, False, True, True):
        with monkeypatch.context() as patch:
            if broken:
                _break_due_query(patch)
            await background_tasks_queue.process_pending_notifications_job()

    assert _rows(db, LOOP) == []


async def test_un_fallo_al_evaluar_no_rompe_el_job(db, admin, dispatched, monkeypatch):
    """#471: el job sigue despachando aunque evaluate_operational_alerts lance."""
    calls: list[bool] = []

    async def _boom(*, cycle_failed, now=None):
        calls.append(cycle_failed)
        raise RuntimeError("evaluacion rota")

    monkeypatch.setattr(_alerts(), "evaluate_operational_alerts", _boom)
    monkeypatch.setattr(background_tasks_queue, "evaluate_operational_alerts", _boom, raising=False)
    due_id = uuid.uuid4()
    db.add(
        models.NotificationEvent(
            id=due_id,
            company_id=None,
            kind=VERIFICATION,
            target_user_id=admin.id,
            title="Fallo",
            body="Cuerpo",
            url="/admin/users",
            status="pendiente",
            deliver_after=datetime.now(UTC) - _minutes(1),
        )
    )
    db.commit()

    await background_tasks_queue.process_pending_notifications_job()

    assert calls == [False]
    assert str(due_id) in dispatched
