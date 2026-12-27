"""Despacho de avisos de turno (issue #97, F2 push) con dobles en memoria.

No hay BD ni servicios push: el emisor, el email de respaldo, los repositorios y el reloj se sustituyen.
Los nombres de puertos y metodos de los dobles son el contrato que debe cumplir la implementacion:
  - NotificationEventRepositoryPort: add_all, get_by_id, mark_status(event_id, status, at), increment_attempts(event_id),
    delete_older_than(cutoff, limit) -> int
  - NotificationSettingsRepositoryPort: get(company_id)
  - PushSubscriptionRepositoryPort: list_active_by_user, mark_success, mark_disabled (ya existentes)
  - BackupEmailPort: send_notification(user_id, event)
  - NotificationQueuePort: enqueue(event_ids) (sincrono, no espera al envio)

Reglas: #97 (criterio 2: el alta no espera al emisor; 410 sin reintento; fallo temporal hasta MAX_ATTEMPTS;
criterio 3: email de respaldo), R-ACC-19 no aplica aqui. Retencion de 90 dias acotada por lote.
"""

import dataclasses
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import BackgroundTasks
from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.domain.entities.notification_event import (
    KIND_BROADCAST,
    KIND_WORK_LOG_ASSIGNED,
    KIND_WORK_LOG_CANCELLED,
    KIND_WORK_LOG_CHANGED,
    NotificationEvent,
)
from src.push.domain.notification_policy import (
    CLEANUP_BATCH_SIZE,
    MAX_ATTEMPTS,
    RETENTION_DAYS,
    WORK_LOG_NOTIFICATION_URL,
)
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue
from src.push.infrastructure.webpush_sender import WebPushSender

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
COMPANY_ID = str(uuid.uuid4())


# ---------------------------------------------------------------- dobles en memoria


class FakeEventRepository:
    def __init__(self):
        self.rows: dict[str, NotificationEvent] = {}

    def add(self, event: NotificationEvent) -> None:
        self.rows[str(event.id)] = event

    async def add_all(self, events: list[NotificationEvent]) -> None:
        for event in events:
            self.add(event)

    async def get_by_id(self, event_id: str) -> NotificationEvent | None:
        return self.rows.get(str(event_id))

    async def rollback(self) -> None:
        """Doble sin transaccion real: no hay nada que revertir."""

    async def mark_status(self, event_id: str, status: str, at: datetime | None = None) -> None:
        row = self.rows[str(event_id)]
        changes = {"status": status}
        if at is not None:
            changes["sent_at"] = at
        self.rows[str(event_id)] = dataclasses.replace(row, **changes)

    async def increment_attempts(self, event_id: str) -> int:
        row = self.rows[str(event_id)]
        attempts = row.attempts + 1
        self.rows[str(event_id)] = dataclasses.replace(row, attempts=attempts)
        return attempts

    async def delete_older_than(self, cutoff: datetime, limit: int) -> int:
        old = sorted(
            (row for row in self.rows.values() if row.created_at < cutoff),
            key=lambda row: row.created_at,
        )[:limit]
        for row in old:
            del self.rows[str(row.id)]
        return len(old)


class FakeSettingsRepository:
    def __init__(self, settings=None):
        self._settings = settings

    async def get(self, company_id: str):
        return self._settings


class FakeSubscriptionRepository:
    def __init__(self):
        self.rows: list = []
        self.successes: list[str] = []
        self.disabled: list[str] = []

    async def list_active_by_user(self, user_id: str) -> list:
        # El puerto devuelve entidades con atributos (sub.id, sub.endpoint), no diccionarios.
        from types import SimpleNamespace

        return [SimpleNamespace(**row) for row in self.rows if row["user_id"] == user_id and row["active"]]

    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        self.successes.append(subscription_id)

    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        self.disabled.append(subscription_id)
        for row in self.rows:
            if row["id"] == subscription_id:
                row["active"] = False


class ScriptedSender(PushSenderPort):
    """Emisor falso: por endpoint, una lista de resultados que se consumen en orden ("ok" o una excepcion)."""

    def __init__(self, scripts: dict[str, list] | None = None):
        self.scripts = {k: list(v) for k, v in (scripts or {}).items()}
        self.calls: list[str] = []

    async def send(self, subscription, payload: dict) -> None:
        self.calls.append(subscription.endpoint)
        queue = self.scripts.get(subscription.endpoint)
        outcome = queue.pop(0) if queue else "ok"
        if outcome != "ok":
            raise outcome


class FakeBackupEmail:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    async def send_notification(self, user_id: str, event: NotificationEvent) -> None:
        self.sent.append((user_id, str(event.id)))


def _event(kind=KIND_WORK_LOG_ASSIGNED, created_at=NOW, status="pendiente", attempts=0, user_id=None) -> NotificationEvent:
    return NotificationEvent(
        id=str(uuid.uuid4()),
        company_id=COMPANY_ID,
        kind=kind,
        target_user_id=user_id or str(uuid.uuid4()),
        title="Nuevo turno",
        body="Tienes un turno en tu escuela",
        url=WORK_LOG_NOTIFICATION_URL,
        created_by=None,
        created_at=created_at,
        sent_at=None,
        status=status,
        attempts=attempts,
    )


def _settings(*, email_fallback: bool = False):
    from types import SimpleNamespace

    return SimpleNamespace(company_id=COMPANY_ID, mode="automatico", email_fallback=email_fallback, templates={})


def _sub(user_id: str, endpoint: str | None = None, active: bool = True) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "endpoint": endpoint or f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}",
        "active": active,
    }


class FakePreferencesAllOn:
    """Preferencias push activas para cualquier usuario (#99): el despachador de #97 envia como antes."""

    async def get(self, company_id: str, user_id: str):
        from src.push.domain.entities.push_preferences import PushPreferences

        return PushPreferences(company_id=str(company_id), user_id=str(user_id), push_enabled=True)

    async def save(self, preferences):
        return preferences


class Harness:
    """Agrupa dobles y construye el caso de uso con reloj fijo y espera nula (sin dormir en los reintentos)."""

    def __init__(self, *, settings=None, sender=None):
        self.events = FakeEventRepository()
        self.subscriptions = FakeSubscriptionRepository()
        self.sender = sender or ScriptedSender()
        self.backup = FakeBackupEmail()
        self.settings = FakeSettingsRepository(settings if settings is not None else _settings())
        self.sleeps: list[float] = []

    async def _sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def use_case(self) -> DispatchNotificationUseCase:
        return DispatchNotificationUseCase(
            events=self.events,
            settings=self.settings,
            subscriptions=self.subscriptions,
            sender=self.sender,
            backup_email=self.backup,
            preferences=FakePreferencesAllOn(),
            now=lambda: NOW,
            sleep=self._sleep,
        )


# ---------------------------------------------------------------- alta no bloqueante (#97 criterio 2)


def test_encolado_no_invoca_al_emisor_ni_espera_el_envio():
    """#97 criterio 2: encolar solo registra la tarea en BackgroundTasks; el emisor no se llama en la peticion."""
    background = BackgroundTasks()
    queue = BackgroundTasksQueue(background)

    with patch.object(WebPushSender, "send") as send:
        queue.enqueue([str(uuid.uuid4())])

    send.assert_not_called()
    assert len(background.tasks) == 1


# ---------------------------------------------------------------- resultados por suscripcion


@pytest.mark.asyncio
async def test_envio_correcto_marca_el_evento_enviado_con_sent_at():
    """#97 criterio 2: exito en la suscripcion -> evento enviado, sent_at fijado y mark_success de la suscripcion."""
    user_id = str(uuid.uuid4())
    h = Harness()
    sub = _sub(user_id)
    h.subscriptions.rows.append(sub)
    event = _event(user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    stored = h.events.rows[str(event.id)]
    assert stored.status == "enviado"
    assert stored.sent_at == NOW
    assert h.subscriptions.successes == [sub["id"]]
    assert h.subscriptions.disabled == []


@pytest.mark.asyncio
async def test_410_deshabilita_la_suscripcion_sin_reintentar():
    """#97 criterio 2: 410 (PushSubscriptionGoneError) -> mark_disabled y ningun reintento para esa suscripcion."""
    user_id = str(uuid.uuid4())
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"
    sender = ScriptedSender({endpoint: [PushSubscriptionGoneError("gone")]})
    h = Harness(sender=sender)
    sub = _sub(user_id, endpoint=endpoint)
    h.subscriptions.rows.append(sub)
    event = _event(user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert sender.calls == [endpoint]
    assert h.subscriptions.disabled == [sub["id"]]
    assert h.subscriptions.rows[0]["active"] is False
    assert h.sleeps == []


@pytest.mark.asyncio
async def test_error_temporal_reintenta_hasta_max_attempts_y_acaba_fallido():
    """#97 criterio 2: PushSendError en todos los intentos -> MAX_ATTEMPTS llamadas, attempts = MAX_ATTEMPTS, evento fallido."""
    user_id = str(uuid.uuid4())
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"
    sender = ScriptedSender({endpoint: [PushSendError("timeout")] * (MAX_ATTEMPTS + 2)})
    h = Harness(sender=sender)
    sub = _sub(user_id, endpoint=endpoint)
    h.subscriptions.rows.append(sub)
    event = _event(user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert sender.calls == [endpoint] * MAX_ATTEMPTS
    stored = h.events.rows[str(event.id)]
    assert stored.attempts == MAX_ATTEMPTS
    assert stored.status == "fallido"
    assert h.subscriptions.disabled == []


@pytest.mark.asyncio
async def test_error_temporal_que_se_recupera_queda_enviado():
    """#97 criterio 2: un fallo temporal seguido de exito deja el evento enviado tras el reintento."""
    user_id = str(uuid.uuid4())
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"
    sender = ScriptedSender({endpoint: [PushSendError("timeout"), "ok"]})
    h = Harness(sender=sender)
    h.subscriptions.rows.append(_sub(user_id, endpoint=endpoint))
    event = _event(user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert len(sender.calls) == 2
    assert h.events.rows[str(event.id)].status == "enviado"


@pytest.mark.asyncio
async def test_evento_ya_enviado_no_se_vuelve_a_enviar():
    """#97 criterio 2: solo se despachan eventos pendientes; un evento enviado no genera llamadas al emisor."""
    user_id = str(uuid.uuid4())
    h = Harness()
    h.subscriptions.rows.append(_sub(user_id))
    event = _event(user_id=user_id, status="enviado")
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []


# ---------------------------------------------------------------- email de respaldo (#97 criterio 3)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [KIND_WORK_LOG_ASSIGNED, KIND_WORK_LOG_CANCELLED], ids=["assigned", "cancelled"])
async def test_respaldo_envia_email_sin_suscripcion_activa(kind):
    """#97 criterio 3: email_fallback activo, kind assigned/cancelled y sin suscripcion activa -> email de respaldo."""
    user_id = str(uuid.uuid4())
    h = Harness(settings=_settings(email_fallback=True))
    h.subscriptions.rows.append(_sub(user_id, active=False))
    event = _event(kind=kind, user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.backup.sent == [(user_id, str(event.id))]
    assert h.sender.calls == []


@pytest.mark.asyncio
async def test_respaldo_desactivado_no_envia_email_y_descarta():
    """#97 criterio 3: email_fallback desactivado y sin suscripcion -> no hay email y el evento queda descartado."""
    user_id = str(uuid.uuid4())
    h = Harness(settings=_settings(email_fallback=False))
    event = _event(kind=KIND_WORK_LOG_ASSIGNED, user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.backup.sent == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_respaldo_no_aplica_a_work_log_changed():
    """#97 criterio 3: el email de respaldo solo cubre assigned y cancelled; changed sin suscripcion se descarta."""
    user_id = str(uuid.uuid4())
    h = Harness(settings=_settings(email_fallback=True))
    event = _event(kind=KIND_WORK_LOG_CHANGED, user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.backup.sent == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_respaldo_no_aplica_a_broadcast():
    """#97 criterio 3: broadcast no tiene email de respaldo aunque el ajuste este activo."""
    user_id = str(uuid.uuid4())
    h = Harness(settings=_settings(email_fallback=True))
    event = _event(kind=KIND_BROADCAST, user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.backup.sent == []


@pytest.mark.asyncio
async def test_con_suscripcion_activa_no_se_usa_el_respaldo():
    """#97 criterio 3: si hay suscripcion activa y el envio funciona, no se manda email."""
    user_id = str(uuid.uuid4())
    h = Harness(settings=_settings(email_fallback=True))
    h.subscriptions.rows.append(_sub(user_id))
    event = _event(kind=KIND_WORK_LOG_ASSIGNED, user_id=user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.backup.sent == []
    assert h.events.rows[str(event.id)].status == "enviado"


# ---------------------------------------------------------------- retencion (#97, 90 dias acotado)


@pytest.mark.asyncio
async def test_retencion_conserva_los_eventos_recientes():
    """#97 retencion: eventos de hace 89 dias se conservan."""
    h = Harness()
    recent = _event(created_at=NOW - timedelta(days=RETENTION_DAYS - 1))
    h.events.add(recent)

    await h.use_case().execute([])

    assert str(recent.id) in h.events.rows


@pytest.mark.asyncio
async def test_retencion_borra_eventos_de_mas_de_90_dias_en_lotes_acotados():
    """#97 retencion: se borran eventos de mas de 90 dias, como mucho CLEANUP_BATCH_SIZE por ejecucion (LIMIT)."""
    h = Harness()
    old_total = CLEANUP_BATCH_SIZE + 5
    for _ in range(old_total):
        h.events.add(_event(created_at=NOW - timedelta(days=RETENTION_DAYS + 1)))
    recent = _event(created_at=NOW - timedelta(days=1))
    h.events.add(recent)

    await h.use_case().execute([])

    remaining_old = [row for row in h.events.rows.values() if row.created_at < NOW - timedelta(days=RETENTION_DAYS)]
    assert len(remaining_old) == old_total - CLEANUP_BATCH_SIZE
    assert str(recent.id) in h.events.rows
