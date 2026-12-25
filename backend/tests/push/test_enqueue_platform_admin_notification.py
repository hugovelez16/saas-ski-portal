"""Encolado de avisos de plataforma para los administradores (issue #467, seccion 3.1), con dobles en memoria.

Reglas: #467 seccion 3.1 (un evento por PA activo con company_id NULL, add_all confirma antes de encolar, sin
destinatarios no se inserta ni se encola, nunca propaga excepciones; mismo criterio que
EnqueueWorkLogNotificationsUseCase, #97).
"""

import logging
import uuid
from datetime import UTC, datetime

import pytest

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
PA_A = str(uuid.uuid4())
PA_B = str(uuid.uuid4())
CREATED_BY = str(uuid.uuid4())


class FakeRecipients:
    def __init__(self, ids=None, error: Exception | None = None):
        self.ids = [PA_A, PA_B] if ids is None else ids
        self.error = error

    async def list_active_admin_ids(self) -> list[str]:
        if self.error is not None:
            raise self.error
        return list(self.ids)


class FakeEvents:
    def __init__(self, error: Exception | None = None):
        self.added: list = []
        self.error = error
        self.calls: list[str] = []

    async def add_all(self, events) -> None:
        self.calls.append("add_all")
        if self.error is not None:
            raise self.error
        self.added.extend(events)


class FakeQueue:
    def __init__(self, events: FakeEvents, error: Exception | None = None):
        self.enqueued: list[list[str]] = []
        self.error = error
        self._events = events

    def enqueue(self, event_ids: list[str]) -> None:
        self._events.calls.append("enqueue")
        if self.error is not None:
            raise self.error
        self.enqueued.append(list(event_ids))


def _use_case(*, recipients=None, events=None, queue=None):
    from src.push.application.use_cases.enqueue_platform_admin_notification import (
        EnqueuePlatformAdminNotificationUseCase,
    )

    events = events if events is not None else FakeEvents()
    queue = queue if queue is not None else FakeQueue(events)
    use_case = EnqueuePlatformAdminNotificationUseCase(
        recipients=recipients if recipients is not None else FakeRecipients(),
        events=events,
        queue=queue,
        now=lambda: NOW,
    )
    return use_case, events, queue


# --- Caso feliz ---


async def test_crea_un_evento_por_pa_activo_con_company_nula_y_pendiente():
    """#467 seccion 3.1: un NotificationEvent por PA activo, company_id None, estado pendiente y payload fijo."""
    from src.push.domain.admin_notification_policy import build_admin_payload

    use_case, events, _ = _use_case()

    await use_case.execute(kind="pa_verification_email_failed", created_by=CREATED_BY)

    assert len(events.added) == 2
    expected = build_admin_payload("pa_verification_email_failed")
    for event in events.added:
        assert event.company_id is None
        assert event.status == "pendiente"
        assert event.kind == "pa_verification_email_failed"
        assert event.title == expected["title"]
        assert event.body == expected["body"]
        assert event.url == expected["url"]
        assert event.created_by == CREATED_BY
        assert event.created_at == NOW
        assert event.sent_at is None
        assert event.attempts == 0
        assert event.deliver_after is None
        assert event.expires_at is None
    assert sorted(event.target_user_id for event in events.added) == sorted([PA_A, PA_B])


async def test_cada_evento_tiene_un_id_uuid_distinto():
    """#467 seccion 3.1: el id de cada aviso es un uuid4 en texto, unico por PA."""
    use_case, events, _ = _use_case()

    await use_case.execute(kind="pa_support_report_created")

    ids = [event.id for event in events.added]
    assert len(set(ids)) == 2
    for event_id in ids:
        assert str(uuid.UUID(event_id)) == event_id


async def test_confirma_con_add_all_y_despues_encola_los_mismos_ids():
    """#467 seccion 3.1: add_all se ejecuta antes que enqueue y la cola recibe exactamente los ids insertados."""
    use_case, events, queue = _use_case()

    returned = await use_case.execute(kind="pa_support_report_created")

    assert events.calls == ["add_all", "enqueue"]
    assert queue.enqueued == [[event.id for event in events.added]]
    assert returned == [event.id for event in events.added]


async def test_count_se_refleja_en_el_cuerpo_del_aviso():
    """#467 seccion 3.1: count se pasa a build_admin_payload y aparece en el body del evento."""
    use_case, events, _ = _use_case()

    await use_case.execute(kind="pa_company_push_failures", count=4)

    assert all("4" in event.body and "{n}" not in event.body for event in events.added)


# --- Sin destinatarios ---


async def test_sin_pa_activos_no_inserta_ni_encola():
    """#467 seccion 3.1: sin destinatarios devuelve [] y no llama a add_all ni a enqueue."""
    use_case, events, queue = _use_case(recipients=FakeRecipients(ids=[]))

    returned = await use_case.execute(kind="pa_support_report_created")

    assert returned == []
    assert events.calls == []
    assert queue.enqueued == []


# --- Nunca propaga ---


async def test_kind_invalido_devuelve_lista_vacia_y_registra(caplog):
    """#467 seccion 3.1: un kind fuera de PA_KINDS no propaga; devuelve [], no inserta ni encola y deja traza."""
    use_case, events, queue = _use_case()

    with caplog.at_level(logging.DEBUG):
        returned = await use_case.execute(kind="work_log_assigned")

    assert returned == []
    assert events.calls == []
    assert queue.enqueued == []
    assert any(record.levelno >= logging.WARNING for record in caplog.records)


async def test_fallo_al_resolver_destinatarios_devuelve_lista_vacia(caplog):
    """#467 seccion 3.1: un error al leer los administradores no se propaga; devuelve [] y registra el fallo."""
    use_case, events, queue = _use_case(recipients=FakeRecipients(error=RuntimeError("bd caida")))

    with caplog.at_level(logging.DEBUG):
        returned = await use_case.execute(kind="pa_support_report_created")

    assert returned == []
    assert events.calls == []
    assert queue.enqueued == []
    assert any(record.levelno >= logging.WARNING for record in caplog.records)


async def test_fallo_de_add_all_devuelve_lista_vacia_y_no_encola(caplog):
    """#467 seccion 3.1: si add_all falla no se encola nada y el error no sale del caso de uso."""
    events = FakeEvents(error=RuntimeError("commit fallido"))
    use_case, _, queue = _use_case(events=events)

    with caplog.at_level(logging.DEBUG):
        returned = await use_case.execute(kind="pa_support_report_created")

    assert returned == []
    assert events.calls == ["add_all"]
    assert queue.enqueued == []
    assert any(record.levelno >= logging.WARNING for record in caplog.records)


async def test_fallo_de_enqueue_devuelve_lista_vacia_sin_propagar(caplog):
    """#467 seccion 3.1: si la cola falla tras confirmar, el caso de uso devuelve [] y registra el error."""
    events = FakeEvents()
    queue = FakeQueue(events, error=RuntimeError("cola caida"))
    use_case, _, _ = _use_case(events=events, queue=queue)

    with caplog.at_level(logging.DEBUG):
        returned = await use_case.execute(kind="pa_support_report_created")

    assert returned == []
    assert events.calls == ["add_all", "enqueue"]
    assert any(record.levelno >= logging.WARNING for record in caplog.records)


@pytest.mark.parametrize("kind", ["pa_user_registered", "pa_push_loop_failing"])
async def test_kinds_validos_se_encolan_sin_error(kind):
    """#467 seccion 3.1: kinds de PA validos (con y sin {n}) llegan a la cola con sus ids."""
    use_case, events, queue = _use_case()

    returned = await use_case.execute(kind=kind, count=None)

    assert len(returned) == 2
    assert queue.enqueued == [returned]
    assert len(events.added) == 2
