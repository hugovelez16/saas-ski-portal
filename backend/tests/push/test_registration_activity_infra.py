"""Adaptador de actividad de altas publicas sobre SQLite en memoria (issue #469, seccion C).

Reglas: #469 seccion C (conteo de user.registered desde since; resumen enviado = aviso pa_user_registered con body
distinto del individual) y #469 seccion B (rafagas con el EnqueuePlatformAdminNotificationUseCase real). El encolado
usa BackgroundTasksQueue sobre un BackgroundTasks sin ejecutar: no hay correo ni despacho real.
"""

import uuid
from datetime import UTC, datetime, timedelta

import models
from audit import AuditAction
from fastapi import BackgroundTasks
from src.push.application.use_cases.enqueue_platform_admin_notification import (
    EnqueuePlatformAdminNotificationUseCase,
)
from src.push.application.use_cases.notify_public_registration import NotifyPublicRegistrationUseCase
from src.push.domain.admin_notification_policy import ADMIN_PAYLOADS, USER_REGISTERED_SUMMARY_BODY
from src.push.domain.entities.notification_event import STATUS_PENDING, NotificationEvent
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients
from src.push.infrastructure.registration_activity import SqlAlchemyRegistrationActivity

from tests.factories import make_user

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
KIND = "pa_user_registered"
NORMAL_BODY = ADMIN_PAYLOADS[KIND]["body"]
SUMMARY_11 = USER_REGISTERED_SUMMARY_BODY.replace("{n}", "11")


def _register_audit(db, at: datetime, action: str = AuditAction.USER_REGISTERED) -> None:
    db.add(models.AuditLog(action=action, created_at=at))
    db.commit()


def _events_of_kind(db, target_user_id) -> list[models.NotificationEvent]:
    """Avisos pa_user_registered dirigidos a `target_user_id`: otros workers pueden dejar avisos en la BD compartida."""
    return (
        db.query(models.NotificationEvent)
        .filter_by(kind=KIND, target_user_id=target_user_id)
        .order_by(models.NotificationEvent.created_at)
        .all()
    )


def _enqueue_use_case(db, at: datetime) -> EnqueuePlatformAdminNotificationUseCase:
    return EnqueuePlatformAdminNotificationUseCase(
        recipients=SqlAlchemyPlatformAdminRecipients(db),
        events=SqlAlchemyNotificationEventRepository(db),
        queue=BackgroundTasksQueue(BackgroundTasks()),
        now=lambda: at,
    )


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _alta(db, at: datetime) -> None:
    """Simula un alta publica confirmada en `at`: registra la auditoria y ejecuta el aviso como en produccion."""
    _register_audit(db, at)
    use_case = NotifyPublicRegistrationUseCase(
        activity=SqlAlchemyRegistrationActivity(db),
        enqueue=_enqueue_use_case(db, at),
        now=lambda: at,
    )
    await use_case.execute()


# --- Conteo de altas (seccion C) ---


async def test_cuenta_solo_altas_user_registered_desde_since_inclusive(db):
    """#469 seccion C: cuenta user.registered con created_at >= since; ignora otras acciones y altas anteriores."""
    since = NOW - timedelta(minutes=60)
    _register_audit(db, NOW - timedelta(minutes=61))
    _register_audit(db, since)
    _register_audit(db, NOW)
    _register_audit(db, NOW, action="user.created")

    count = await SqlAlchemyRegistrationActivity(db).count_registrations_since(since)

    assert count == 2


async def test_sin_altas_en_la_ventana_el_conteo_es_cero(db):
    """#469 seccion C: sin registros en la ventana devuelve 0."""
    _register_audit(db, NOW - timedelta(hours=3))

    assert await SqlAlchemyRegistrationActivity(db).count_registrations_since(NOW - timedelta(minutes=60)) == 0


# --- Resumen enviado (seccion C) ---


async def test_resumen_enviado_false_sin_avisos_de_registro(db):
    """#469 seccion C: sin avisos pa_user_registered en la ventana, no hay resumen enviado."""
    assert await SqlAlchemyRegistrationActivity(db).summary_sent_since(NOW - timedelta(minutes=60)) is False


async def test_aviso_individual_no_cuenta_como_resumen(db):
    """#469 seccion C: un aviso pa_user_registered con el body normal no es un resumen."""
    admin = make_user(db, role="admin")
    await SqlAlchemyNotificationEventRepository(db).add_all([_event(str(admin.id), NORMAL_BODY, NOW)])

    assert await SqlAlchemyRegistrationActivity(db).summary_sent_since(NOW - timedelta(minutes=60)) is False


async def test_resumen_dentro_de_la_ventana_cuenta_como_enviado(db):
    """#469 seccion C: un aviso pa_user_registered con el body de resumen en la ventana cuenta como enviado."""
    admin = make_user(db, role="admin")
    await SqlAlchemyNotificationEventRepository(db).add_all([_event(str(admin.id), SUMMARY_11, NOW)])

    assert await SqlAlchemyRegistrationActivity(db).summary_sent_since(NOW - timedelta(minutes=60)) is True


async def test_resumen_fuera_de_la_ventana_no_cuenta(db):
    """#469 seccion C: un resumen anterior a since no bloquea un nuevo resumen."""
    admin = make_user(db, role="admin")
    old = NOW - timedelta(minutes=61)
    await SqlAlchemyNotificationEventRepository(db).add_all([_event(str(admin.id), SUMMARY_11, old)])

    assert await SqlAlchemyRegistrationActivity(db).summary_sent_since(NOW - timedelta(minutes=60)) is False


# --- Rafaga completa con el caso de uso real (seccion B/C) ---


async def test_rafaga_de_altas_produce_avisos_individuales_un_resumen_y_nada_mas(db):
    """#469 seccion C: 10 altas -> 10 avisos; la 11.a -> 1 resumen; la 12.a -> nada."""
    admin = make_user(db, role="admin")

    for _ in range(10):
        await _alta(db, NOW)
    assert len(_events_of_kind(db, admin.id)) == 10
    assert all(event.body == NORMAL_BODY for event in _events_of_kind(db, admin.id))

    await _alta(db, NOW)
    events = _events_of_kind(db, admin.id)
    summaries = [event for event in events if event.body == SUMMARY_11]
    assert len(events) == 11
    assert len(summaries) == 1
    assert summaries[0].target_user_id == admin.id
    assert summaries[0].company_id is None

    await _alta(db, NOW)
    assert len(_events_of_kind(db, admin.id)) == 11


async def test_resumen_no_se_repite_dentro_de_la_hora_y_si_se_repite_pasada_la_hora(db):
    """#469 seccion C: el resumen cubre 60 min; a los 59 min no se repite, a los 61 min con rafaga vuelve a salir."""
    admin = make_user(db, role="admin")
    for _ in range(11):
        await _alta(db, NOW)
    assert len(_events_of_kind(db, admin.id)) == 11

    # 59 min despues el resumen sigue dentro de la ventana: el alta no genera nada.
    await _alta(db, NOW + timedelta(minutes=59))
    assert len(_events_of_kind(db, admin.id)) == 11

    # 61 min despues el resumen ya no esta en la ventana; con mas de 10 altas en ella sale otro resumen.
    later = NOW + timedelta(minutes=61)
    for _ in range(11):
        await _alta(db, later)
    summaries = [event for event in _events_of_kind(db, admin.id) if event.body == SUMMARY_11]
    assert len(summaries) == 2
    assert sorted(_as_utc(event.created_at) for event in summaries) == [NOW, later]


def _event(target_user_id: str, body: str, created_at: datetime) -> NotificationEvent:
    return NotificationEvent(
        id=str(uuid.uuid4()),
        company_id=None,
        kind=KIND,
        target_user_id=target_user_id,
        title="Nuevo registro publico",
        body=body,
        url="/admin/users",
        created_by=None,
        created_at=created_at,
        sent_at=None,
        status=STATUS_PENDING,
        attempts=0,
    )
