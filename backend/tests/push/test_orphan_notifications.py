"""Avisos huerfanos (#531): pendientes sin deliver_after que el bucle debe reintentar, descartar o no tocar.

Reglas (#531):
  - criterio 1: un huerfano con created_at <= now - ORPHAN_GRACE_MINUTES entra en la lista del bucle y acaba
    enviado o fallido.
  - criterio 2: un huerfano con created_at <= now - ORPHAN_MAX_AGE_HOURS pasa a descartado sin push ni email.
  - criterio 3: un huerfano mas reciente que el margen no se toca por el bucle.
  - criterio 4: una excepcion en un aviso llama a rollback(), deja el aviso fallido y el lote sigue.
  - criterio 5: tras la pasada, la regla pa_notification_queue_backlog no se dispara por huerfanos antiguos.
  - criterio 6: el reintento no cambia la empresa ni el destinatario del aviso.

Los dobles en memoria y el emisor falso vienen de test_notification_dispatch.py. Las pasadas del job y la
regla de cola usan el repositorio SQLAlchemy real sobre SQLite (fixture `db`).

Los minutos de los parametros son literales (1439, 1440, 1441; 9, 10, 11) a proposito: si un constante cambia,
el test de constantes lo avisa y estos casos siguen describiendo la frontera de #531.
"""

import dataclasses
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import database
import models
import pytest
import redis_config
from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.domain import notification_policy as policy
from src.push.domain.entities.notification_event import (
    KIND_PA_NOTIFICATION_QUEUE_BACKLOG,
    KIND_WORK_LOG_ASSIGNED,
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    NotificationEvent,
)
from src.push.infrastructure import background_tasks_queue
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.operational_alerts import reset_operational_alert_state

from tests.conftest import TestingSession
from tests.factories import make_company, make_user
from tests.push.test_notification_dispatch import (
    COMPANY_ID,
    NOW,
    FakeEventRepository,
    FakePreferencesAllOn,
    Harness,
    ScriptedSender,
    _event,
    _settings,
    _sub,
)


def _endpoint() -> str:
    return f"https://push.example.test/{secrets.token_urlsafe(12)}"


def _orphan(
    *, age_minutes: float, user_id: str | None = None, company: bool = True, kind: str = KIND_WORK_LOG_ASSIGNED
) -> NotificationEvent:
    """Aviso pendiente sin deliver_after creado hace `age_minutes`. Con company=False es de plataforma."""
    event = _event(kind=kind, created_at=NOW - timedelta(minutes=age_minutes), user_id=user_id)
    return dataclasses.replace(event, company_id=COMPANY_ID if company else None, deliver_after=None)


class FakeAdminPreferencesPushOn:
    """Preferencias del PA con push activo y sin correo: un aviso operativo de plataforma se enviaria por push."""

    async def get(self, user_id: str):
        from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences

        return AdminNotificationPreferences(user_id=str(user_id), push_enabled=True, email_operational_alerts=False)


def _use_case_with_admin_prefs(h: Harness) -> DispatchNotificationUseCase:
    return DispatchNotificationUseCase(
        events=h.events,
        settings=h.settings,
        subscriptions=h.subscriptions,
        sender=h.sender,
        backup_email=h.backup,
        preferences=FakePreferencesAllOn(),
        now=lambda: NOW,
        sleep=h._sleep,
        admin_preferences=FakeAdminPreferencesPushOn(),
    )


# ---------------------------------------------------------------- dobles con fallos inyectados


class RecordingRollbackRepo(FakeEventRepository):
    """Repositorio en memoria que cuenta las llamadas a rollback()."""

    def __init__(self):
        super().__init__()
        self.rollbacks = 0

    async def rollback(self) -> None:
        self.rollbacks += 1


class FailingReadRepo(RecordingRollbackRepo):
    """get_by_id lanza para el aviso indicado."""

    def __init__(self, failing_id: str):
        super().__init__()
        self.failing_id = failing_id

    async def get_by_id(self, event_id: str):
        if str(event_id) == self.failing_id:
            raise RuntimeError("lectura fallida")
        return await super().get_by_id(event_id)


class FailingFailedMarkRepo(RecordingRollbackRepo):
    """mark_status(fallido) lanza para el aviso indicado; el resto de marcas funcionan."""

    def __init__(self, failing_id: str):
        super().__init__()
        self.failing_id = failing_id

    async def mark_status(self, event_id: str, status: str, at=None) -> None:
        if str(event_id) == self.failing_id and status == STATUS_FAILED:
            raise RuntimeError("escritura fallida")
        await super().mark_status(event_id, status, at)


# ---------------------------------------------------------------- constantes (#531)


def test_constantes_del_margen_y_de_la_antiguedad_maxima():
    """#531: margen de 10 min antes de reintentar un huerfano y 24 h como antiguedad maxima."""
    assert policy.ORPHAN_GRACE_MINUTES == 10
    assert policy.ORPHAN_MAX_AGE_HOURS == 24


# ---------------------------------------------------------------- caso de uso (dobles en memoria)


@pytest.mark.parametrize("company", [True, False], ids=["empresa", "plataforma"])
async def test_huerfano_de_mas_de_24_horas_se_descarta_sin_enviar(company):
    """#531 criterio 2: pendiente sin deliver_after de mas de 24 h pasa a descartado; sin push ni email."""
    h = Harness(settings=_settings(email_fallback=True))
    user = str(uuid.uuid4())
    h.subscriptions.rows.append(_sub(user, endpoint=_endpoint()))
    if company:
        event = _orphan(age_minutes=24 * 60 + 1, user_id=user)
        use_case = h.use_case()
    else:
        # Aviso operativo de plataforma con push del PA activo: si no se descartara, se enviaria.
        event = _orphan(age_minutes=24 * 60 + 1, user_id=user, company=False, kind=KIND_PA_NOTIFICATION_QUEUE_BACKLOG)
        use_case = _use_case_with_admin_prefs(h)
    h.events.add(event)

    await use_case.execute([str(event.id)])

    assert h.events.rows[str(event.id)].status == STATUS_DISCARDED
    assert h.sender.calls == []
    assert h.backup.sent == []


# 24 h = 1440 min. A los 23 h 59 min se envia; en el limite exacto ya se descarta (created_at <= now - 24 h).
@pytest.mark.parametrize(
    ("age_minutes", "esperado"),
    [(1439, STATUS_SENT), (1440, STATUS_DISCARDED), (1441, STATUS_DISCARDED)],
    ids=["23h59", "24h", "24h01"],
)
async def test_limite_de_24_horas_del_huerfano(age_minutes, esperado):
    """#531 criterio 2: el descarte por antiguedad es inclusivo en las 24 h."""
    h = Harness()
    user = str(uuid.uuid4())
    h.subscriptions.rows.append(_sub(user, endpoint=_endpoint()))
    event = _orphan(age_minutes=age_minutes, user_id=user)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.events.rows[str(event.id)].status == esperado


async def test_huerfano_reciente_se_despacha_sin_tocarlo_por_el_margen():
    """#531 criterio 3: la cola de alta despacha el aviso recien creado; el margen solo afecta al bucle."""
    h = Harness()
    user = str(uuid.uuid4())
    endpoint = _endpoint()
    h.subscriptions.rows.append(_sub(user, endpoint=endpoint))
    event = _orphan(age_minutes=5, user_id=user)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.events.rows[str(event.id)].status == STATUS_SENT
    assert h.sender.calls == [endpoint]


async def test_excepcion_al_despachar_deja_fallido_y_el_lote_sigue():
    """#531 criterio 4: excepcion en un aviso -> rollback(), aviso fallido y los demas del lote se procesan."""
    failing_endpoint = _endpoint()
    sender = ScriptedSender({failing_endpoint: [RuntimeError("fallo inesperado del emisor")]})
    h = Harness(sender=sender)
    h.events = RecordingRollbackRepo()
    ids: list[str] = []
    for endpoint in (failing_endpoint, _endpoint(), _endpoint()):
        user = str(uuid.uuid4())
        h.subscriptions.rows.append(_sub(user, endpoint=endpoint))
        event = _orphan(age_minutes=30, user_id=user)
        h.events.add(event)
        ids.append(str(event.id))

    await h.use_case().execute(ids)

    assert [h.events.rows[i].status for i in ids] == [STATUS_FAILED, STATUS_SENT, STATUS_SENT]
    assert h.events.rollbacks == 1


async def test_fallo_al_leer_un_aviso_no_lo_marca_y_el_lote_sigue():
    """#531 criterio 4: si get_by_id falla, el aviso no se marca y el resto del lote se procesa."""
    ids_first = str(uuid.uuid4())
    h = Harness()
    h.events = FailingReadRepo(failing_id=ids_first)
    user_ids: list[str] = []
    ids: list[str] = []
    for index in range(3):
        user = str(uuid.uuid4())
        user_ids.append(user)
        h.subscriptions.rows.append(_sub(user, endpoint=_endpoint()))
        event = _orphan(age_minutes=30, user_id=user)
        if index == 0:
            event = dataclasses.replace(event, id=ids_first)
        h.events.add(event)
        ids.append(str(event.id))

    await h.use_case().execute(ids)

    assert [h.events.rows[i].status for i in ids] == [STATUS_PENDING, STATUS_SENT, STATUS_SENT]


async def test_fallo_al_marcar_fallido_no_detiene_el_lote():
    """#531 criterio 4: si tambien falla mark_status('fallido'), el lote sigue sin propagar la excepcion."""
    failing_endpoint = _endpoint()
    sender = ScriptedSender({failing_endpoint: [RuntimeError("fallo inesperado del emisor")]})
    h = Harness(sender=sender)
    ids: list[str] = []
    first_id = str(uuid.uuid4())
    h.events = FailingFailedMarkRepo(failing_id=first_id)
    for index, endpoint in enumerate((failing_endpoint, _endpoint(), _endpoint())):
        user = str(uuid.uuid4())
        h.subscriptions.rows.append(_sub(user, endpoint=endpoint))
        event = _orphan(age_minutes=30, user_id=user)
        if index == 0:
            event = dataclasses.replace(event, id=first_id)
        h.events.add(event)
        ids.append(str(event.id))

    await h.use_case().execute(ids)

    assert [h.events.rows[i].status for i in ids] == [STATUS_PENDING, STATUS_SENT, STATUS_SENT]
    assert h.events.rollbacks == 2


@pytest.mark.parametrize(
    ("failing", "esperado"),
    [(False, STATUS_SENT), (True, STATUS_FAILED)],
    ids=["envio_ok", "excepcion"],
)
async def test_reintento_conserva_empresa_y_destinatario(failing, esperado):
    """#531 criterio 6: el aviso reintentado conserva empresa y destinatario; nunca va a otro usuario."""
    target = str(uuid.uuid4())
    other = str(uuid.uuid4())
    endpoint_target = _endpoint()
    endpoint_other = _endpoint()
    scripts = {endpoint_target: [RuntimeError("fallo inesperado del emisor")]} if failing else {}
    sender = ScriptedSender(scripts)
    h = Harness(sender=sender)
    h.events = RecordingRollbackRepo()
    h.subscriptions.rows.extend([_sub(target, endpoint=endpoint_target), _sub(other, endpoint=endpoint_other)])
    event = _orphan(age_minutes=30, user_id=target)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    row = h.events.rows[str(event.id)]
    assert row.status == esperado
    assert row.company_id == COMPANY_ID
    assert row.target_user_id == target
    assert sender.calls == [endpoint_target]


# ---------------------------------------------------------------- repositorio real (SQLite)


def _add_event(db, *, company, user, created_at, status=STATUS_PENDING, deliver_after=None) -> models.NotificationEvent:
    row = models.NotificationEvent(
        company_id=company.id,
        kind=KIND_WORK_LOG_ASSIGNED,
        target_user_id=user.id,
        title="Nuevo turno",
        body="Tienes un turno",
        url="/list",
        status=status,
        created_at=created_at,
        deliver_after=deliver_after,
        attempts=0,
    )
    db.add(row)
    db.commit()
    return row


async def test_list_due_pending_incluye_huerfanos_desde_el_margen(db):
    """#531 criterio 1: el bucle recoge huerfanos con created_at <= now - 10 min, tambien los de mas de 24 h."""
    company = make_company(db)
    user = make_user(db)
    too_recent = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=9))
    at_margin = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=10))
    past_margin = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=11))
    very_old = _add_event(db, company=company, user=user, created_at=NOW - timedelta(hours=25))
    repo = SqlAlchemyNotificationEventRepository(db)

    ids = await repo.list_due_pending_ids(NOW, 100)

    assert set(ids) == {str(at_margin.id), str(past_margin.id), str(very_old.id)}
    assert str(too_recent.id) not in ids


async def test_list_due_pending_excluye_no_pendientes_y_aplazados_futuros(db):
    """#531: solo avisos pendientes; un aplazado con deliver_after futuro no entra aunque su created_at sea antiguo."""
    company = make_company(db)
    user = make_user(db)
    old = NOW - timedelta(hours=2)
    _add_event(db, company=company, user=user, created_at=old, status=STATUS_SENT)
    _add_event(db, company=company, user=user, created_at=old, status=STATUS_FAILED)
    _add_event(db, company=company, user=user, created_at=old, deliver_after=NOW + timedelta(minutes=5))
    due_deferred = _add_event(db, company=company, user=user, created_at=old, deliver_after=NOW - timedelta(minutes=1))
    repo = SqlAlchemyNotificationEventRepository(db)

    ids = await repo.list_due_pending_ids(NOW, 100)

    assert ids == [str(due_deferred.id)]


async def test_list_due_pending_ordena_por_coalesce_de_deliver_after_y_created_at(db):
    """#531: el orden es coalesce(deliver_after, created_at); un aplazado creado hace mucho pero vencido hace poco va despues."""
    company = make_company(db)
    user = make_user(db)
    orphan_60 = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=60))
    orphan_30 = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=30))
    deferred = _add_event(
        db,
        company=company,
        user=user,
        created_at=NOW - timedelta(minutes=120),
        deliver_after=NOW - timedelta(minutes=20),
    )
    repo = SqlAlchemyNotificationEventRepository(db)

    ids = await repo.list_due_pending_ids(NOW, 100)

    assert ids == [str(orphan_60.id), str(orphan_30.id), str(deferred.id)]


async def test_list_due_pending_respeta_el_limite_con_huerfanos(db):
    """#531: el limite se aplica sobre la lista combinada y conserva a los mas antiguos."""
    company = make_company(db)
    user = make_user(db)
    oldest = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=60))
    middle = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=30))
    _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=20))
    repo = SqlAlchemyNotificationEventRepository(db)

    ids = await repo.list_due_pending_ids(NOW, 2)

    assert ids == [str(oldest.id), str(middle.id)]


async def test_get_by_id_devuelve_created_at_con_zona_horaria(db):
    """El caso de uso compara created_at con un datetime con zona: el repositorio debe devolverlo con tzinfo.

    conftest.py normaliza las columnas DateTime(timezone=True) de SQLite a UTC; este test comprueba que ese
    supuesto se cumple y no lo oculta.
    """
    company = make_company(db)
    user = make_user(db)
    row = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=30))
    repo = SqlAlchemyNotificationEventRepository(db)

    event = await repo.get_by_id(str(row.id))

    assert event.created_at.tzinfo is not None
    assert event.created_at == NOW - timedelta(minutes=30)


async def test_rollback_del_repositorio_real_revierte_cambios_sin_confirmar(db):
    """#531 criterio 4: rollback() del puerto revierte lo no confirmado de la sesion."""
    company = make_company(db)
    user = make_user(db)
    row = _add_event(db, company=company, user=user, created_at=NOW - timedelta(minutes=30))
    db.query(models.NotificationEvent).filter(models.NotificationEvent.id == row.id).update(
        {models.NotificationEvent.status: STATUS_SENT}, synchronize_session=False
    )
    repo = SqlAlchemyNotificationEventRepository(db)

    await repo.rollback()
    db.expire_all()

    assert db.get(models.NotificationEvent, row.id).status == STATUS_PENDING


# ---------------------------------------------------------------- pasada del bucle con repositorio real


@pytest.fixture
def job_db(db, monkeypatch):
    """Las pasadas del job abren SessionLocal(); se apuntan a la BD de test del fixture `db`."""
    bind = db.get_bind()
    monkeypatch.setattr(
        database, "SessionLocal", lambda: TestingSession(bind=bind, join_transaction_mode="create_savepoint")
    )
    monkeypatch.setattr(redis_config.redis_manager, "ping", lambda: True)
    reset_operational_alert_state()
    yield db
    reset_operational_alert_state()


def _no_reminders(monkeypatch) -> None:
    async def _none():
        return []

    monkeypatch.setattr(background_tasks_queue, "_generate_reminders_job", _none)


async def test_huerfano_pasado_el_margen_lo_recoge_la_pasada_y_acaba_enviado(job_db, monkeypatch):
    """#531 criterios 1 y 6: huerfano de 15 min; la pasada lo envia, queda enviado y conserva empresa y destinatario."""
    db = job_db
    company = make_company(db)
    user = make_user(db)
    endpoint = _endpoint()
    db.add(models.PushPreferences(company_id=company.id, user_id=user.id, push_enabled=True, push_work_logs=True))
    db.add(
        models.PushSubscription(
            user_id=user.id,
            endpoint=endpoint,
            p256dh=secrets.token_urlsafe(16),
            auth=secrets.token_urlsafe(8),
        )
    )
    db.commit()
    row = _add_event(db, company=company, user=user, created_at=datetime.now(UTC) - timedelta(minutes=15))
    sender = ScriptedSender()
    monkeypatch.setattr(background_tasks_queue, "WebPushSender", lambda: sender)
    _no_reminders(monkeypatch)

    await background_tasks_queue.process_pending_notifications_job()

    db.expire_all()
    stored = db.get(models.NotificationEvent, row.id)
    assert stored.status == STATUS_SENT
    assert stored.company_id == company.id
    assert stored.target_user_id == user.id
    assert sender.calls == [endpoint]


async def test_huerfanos_antiguos_no_disparan_la_alerta_de_cola(job_db, monkeypatch):
    """#531 criterio 5: cinco huerfanos de 20 min se tratan en la pasada; la regla de cola no alerta por ellos."""
    db = job_db
    company = make_company(db)
    user = make_user(db)
    make_user(db, role="admin")
    created = datetime.now(UTC) - timedelta(minutes=20)
    for _ in range(5):
        _add_event(db, company=company, user=user, created_at=created)
    monkeypatch.setattr(background_tasks_queue, "WebPushSender", lambda: ScriptedSender())
    _no_reminders(monkeypatch)

    await background_tasks_queue.process_pending_notifications_job()

    db.expire_all()
    still_pending = db.query(models.NotificationEvent).filter(models.NotificationEvent.status == STATUS_PENDING).count()
    backlog_alerts = (
        db.query(models.NotificationEvent)
        .filter(
            models.NotificationEvent.kind == KIND_PA_NOTIFICATION_QUEUE_BACKLOG,
            models.NotificationEvent.company_id.is_(None),
        )
        .count()
    )
    assert still_pending == 0
    assert backlog_alerts == 0
