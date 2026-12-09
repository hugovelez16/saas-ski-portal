"""Correcciones de la ronda 1 de la issue #99: caducidad de avisos de turno y fuente de recordatorios.

Integra el caso de uso de encolado con el despachador mediante dobles en memoria, y prueba la fuente SQL de
recordatorios contra SQLite en memoria (fixture `db`).
"""

import uuid
from datetime import UTC, date, datetime, time
from types import SimpleNamespace

import pytest
from src.push.application.use_cases.enqueue_work_log_notifications import (
    EnqueueWorkLogNotificationsUseCase,
    WorkLogNoticeItem,
)
from src.push.domain.entities.notification_event import KIND_WORK_LOG_ASSIGNED
from src.push.infrastructure.work_log_reminder_source import SqlAlchemyWorkLogReminderSource

from tests.factories import make_company, make_member, make_user, make_work_log
from tests.push.test_notification_preferences import (
    COMPANY_ID,
    NOW,
    FakeEventRepository,
    FakePreferences,
    Harness,
    _prefs,
)

# NOW = 9 dic 2026 22:30 UTC = 23:30 Madrid, dentro del silencio 23:00-07:00 (fin 10 dic 06:00 UTC).


class FakeCompanyRepo:
    async def get_by_id(self, company_id: str):
        return SimpleNamespace(id=company_id, name="Escuela Norte", is_active=True, worklog_definitions={})


class FakeSettings:
    async def get(self, company_id: str):
        return SimpleNamespace(company_id=company_id, mode="automatico", email_fallback=False, templates={})


class FakeModuleGuard:
    async def company_has_push_module(self, company_id: str) -> bool:
        return True


class FakeQueue:
    def enqueue(self, event_ids: list[str]) -> None:
        return None


async def _enqueue(events: FakeEventRepository, item: WorkLogNoticeItem) -> str:
    use_case = EnqueueWorkLogNotificationsUseCase(
        company_repo=FakeCompanyRepo(),
        settings=FakeSettings(),
        events=events,
        queue=FakeQueue(),
        module_guard=FakeModuleGuard(),
    )
    ids = await use_case.execute(
        actor_user_id=str(uuid.uuid4()),
        company_id=COMPANY_ID,
        kind=KIND_WORK_LOG_ASSIGNED,
        items=[item],
        actor_is_platform_admin=False,
        read_only_view=False,
    )
    assert len(ids) == 1
    return ids[0]


@pytest.mark.asyncio
async def test_aviso_de_turno_que_ya_empezo_caduca_al_inicio_del_turno():
    """#99: el aviso real lleva expires_at = inicio del turno en UTC (Madrid CET, UTC+1)."""
    user_id = str(uuid.uuid4())
    harness = Harness(now=NOW, user_id=user_id)
    item = WorkLogNoticeItem(
        target_user_id=user_id, work_type="particular", start_date=date(2026, 12, 9), end_date=date(2026, 12, 9),
        start_time=time(23, 0),
    )

    event_id = await _enqueue(harness.events, item)

    assert harness.events.rows[event_id].expires_at == datetime(2026, 12, 9, 22, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_aviso_de_turno_empezado_en_silencio_se_descarta_y_no_se_envia():
    """#99: en horas de silencio, un aviso de un turno ya empezado se descarta en vez de aplazarse."""
    user_id = str(uuid.uuid4())
    harness = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    item = WorkLogNoticeItem(
        target_user_id=user_id, work_type="particular", start_date=date(2026, 12, 9), end_date=date(2026, 12, 9),
        start_time=time(23, 0),
    )
    event_id = await _enqueue(harness.events, item)

    await harness.use_case().execute([event_id])

    assert harness.sender.calls == []
    assert harness.events.deferred == []
    assert harness.events.rows[event_id].status == "descartado"


@pytest.mark.asyncio
async def test_aviso_de_turno_de_manana_en_silencio_se_aplaza():
    """#99: en horas de silencio, un aviso de un turno de manana queda aplazado hasta el fin del silencio."""
    user_id = str(uuid.uuid4())
    harness = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    item = WorkLogNoticeItem(
        target_user_id=user_id, work_type="particular", start_date=date(2026, 12, 10), end_date=date(2026, 12, 10),
        start_time=time(9, 0),
    )
    event_id = await _enqueue(harness.events, item)

    await harness.use_case().execute([event_id])

    assert harness.sender.calls == []
    assert [d[0] for d in harness.events.deferred] == [event_id]
    assert harness.events.rows[event_id].status == "pendiente"


@pytest.mark.asyncio
async def test_fuente_de_recordatorios_ignora_miembros_dados_de_baja(db):
    """#99: un turno de un miembro con is_active falso no genera recordatorio; el de un miembro activo si."""
    company = make_company(db)
    active = make_user(db)
    inactive = make_user(db)
    make_member(db, active, company)
    make_member(db, inactive, company, is_active=False)
    make_work_log(db, active, company, start_date=date(2026, 12, 9), start_time=time(23, 30))
    make_work_log(db, inactive, company, start_date=date(2026, 12, 9), start_time=time(23, 30))

    rows = await SqlAlchemyWorkLogReminderSource(db).list_starting_between(
        datetime(2026, 12, 9, 22, 0, tzinfo=UTC), datetime(2026, 12, 9, 23, 0, tzinfo=UTC)
    )

    assert [row.user_id for row in rows] == [str(active.id)]
