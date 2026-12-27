"""Preferencias push, horas de silencio, recordatorio de turno y consentimiento (issue #99) con dobles en memoria.

No hay BD ni servicios push: emisor, repositorios, fuente de turnos y reloj se sustituyen. Los modulos nuevos se
importan dentro de helpers para que cada test falle por separado mientras no exista la implementacion.

Contratos (issue #99, contrato tecnico):
  - DispatchNotificationUseCase(..., preferences=PushPreferencesRepositoryPort, now=callable)
  - quiet_window_end(now_utc, quiet_hours) -> datetime | None; validate_quiet_hours(quiet_hours) -> None
  - kind_preference_field(kind) -> str
  - GenerateWorkLogRemindersUseCase(source, preferences, events, settings, module_guard, now).execute() -> ids
  - SavePushPreferencesUseCase(preferences, now).execute(company_id, user_id, push_enabled, push_work_logs,
    push_broadcasts, quiet_hours)
"""

import dataclasses
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.domain import notification_policy as policy
from src.push.domain.entities.company_notification_settings import CompanyNotificationSettings
from src.push.domain.entities.notification_event import (
    KIND_BROADCAST,
    KIND_WORK_LOG_ASSIGNED,
    KIND_WORK_LOG_CHANGED,
    NotificationEvent,
)
from src.push.domain.ports.push_sender_port import PushSenderPort
from src.shared.domain.domain_exceptions import ValidationDomainException

# 9 dic 2026 22:30 UTC = 23:30 en Madrid (CET, UTC+1): dentro de una ventana 23:00-07:00 Europe/Madrid.
NOW = datetime(2026, 12, 9, 22, 30, tzinfo=UTC)
# Fin de la ventana 23:00-07:00 Madrid: 10 dic 07:00 Madrid = 06:00 UTC.
QUIET_END = datetime(2026, 12, 10, 6, 0, tzinfo=UTC)
# 9 dic 13:00 Madrid: fuera de la ventana 23:00-07:00.
DAYTIME = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
QUIET_HOURS = {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid"}
COMPANY_ID = str(uuid.uuid4())


def _prefs_cls():
    from src.push.domain.entities.push_preferences import PushPreferences

    return PushPreferences


def _prefs(user_id: str, **overrides):
    """Preferencias con push activo por defecto y horas de silencio 23:00-07:00 Madrid."""
    values = {
        "company_id": COMPANY_ID,
        "user_id": user_id,
        "push_enabled": True,
        "push_work_logs": True,
        "push_broadcasts": True,
        "quiet_hours": QUIET_HOURS,
        "consent_at": None,
        "consent_revoked_at": None,
    }
    values.update(overrides)
    return _prefs_cls()(**values)


# ---------------------------------------------------------------- dobles del despachador


class FakePreferences:
    """Repositorio de preferencias en memoria, indexado por (company_id, user_id)."""

    def __init__(self, *rows):
        self.rows = {(p.company_id, p.user_id): p for p in rows}
        self.saved: list = []

    async def get(self, company_id: str, user_id: str):
        return self.rows.get((str(company_id), str(user_id)))

    async def save(self, preferences):
        self.rows[(preferences.company_id, preferences.user_id)] = preferences
        self.saved.append(preferences)
        return preferences


class FakeEventRepository:
    def __init__(self):
        self.rows: dict[str, NotificationEvent] = {}
        self.deferred: list[tuple[str, datetime]] = []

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
        self.rows[str(event_id)] = dataclasses.replace(row, attempts=row.attempts + 1)
        return row.attempts + 1

    async def delete_older_than(self, cutoff: datetime, limit: int) -> int:
        return 0

    async def defer(self, event_id: str, deliver_after: datetime) -> None:
        self.deferred.append((str(event_id), deliver_after))
        row = self.rows[str(event_id)]
        self.rows[str(event_id)] = dataclasses.replace(row, deliver_after=deliver_after)


class FakeSettingsRepository:
    def __init__(self, email_fallback: bool = False):
        self._settings = SimpleNamespace(
            company_id=COMPANY_ID, mode="automatico", email_fallback=email_fallback, templates={}
        )

    async def get(self, company_id: str):
        return self._settings


class FakeSubscriptionRepository:
    def __init__(self, user_id: str | None = None):
        self.rows = []
        if user_id is not None:
            self.rows.append(SimpleNamespace(id=str(uuid.uuid4()), endpoint=_endpoint(), user_id=user_id))

    async def list_active_by_user(self, user_id: str) -> list:
        return [row for row in self.rows if row.user_id == user_id]

    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        return None

    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        return None


class RecordingSender(PushSenderPort):
    def __init__(self):
        self.calls: list[str] = []

    async def send(self, subscription, payload: dict) -> None:
        self.calls.append(subscription.endpoint)


class FakeBackupEmail:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    async def send_notification(self, user_id: str, event: NotificationEvent) -> None:
        self.sent.append((user_id, str(event.id)))


def _endpoint() -> str:
    return f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(12)}"


def _event(user_id: str, kind: str = KIND_WORK_LOG_ASSIGNED, **overrides) -> NotificationEvent:
    values = {
        "id": str(uuid.uuid4()),
        "company_id": COMPANY_ID,
        "kind": kind,
        "target_user_id": user_id,
        "title": "Nuevo turno",
        "body": "Tienes un turno en tu escuela",
        "url": policy.WORK_LOG_NOTIFICATION_URL,
        "created_by": None,
        "created_at": NOW,
        "sent_at": None,
        "status": "pendiente",
        "attempts": 0,
    }
    values.update(overrides)
    return NotificationEvent(**values)


class Harness:
    """Caso de uso del despachador con reloj fijo en `now`."""

    def __init__(self, *, now: datetime, preferences=None, email_fallback: bool = False, user_id: str):
        self.events = FakeEventRepository()
        self.preferences = preferences if preferences is not None else FakePreferences()
        self.subscriptions = FakeSubscriptionRepository(user_id=user_id)
        self.sender = RecordingSender()
        self.backup = FakeBackupEmail()
        self.settings = FakeSettingsRepository(email_fallback=email_fallback)
        self.now = now

    async def _sleep(self, seconds: float) -> None:
        return None

    def use_case(self) -> DispatchNotificationUseCase:
        return DispatchNotificationUseCase(
            events=self.events,
            settings=self.settings,
            subscriptions=self.subscriptions,
            sender=self.sender,
            backup_email=self.backup,
            preferences=self.preferences,
            now=lambda: self.now,
            sleep=self._sleep,
        )


# ---------------------------------------------------------------- despachador: preferencias (#99)


@pytest.mark.asyncio
async def test_push_enabled_falso_no_envia_y_descarta():
    """#99 despachador paso 3: con push_enabled falso no se envia push y, sin respaldo, el aviso queda descartado."""
    user_id = str(uuid.uuid4())
    h = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id, push_enabled=False)))
    event = _event(user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_sin_fila_de_preferencias_no_envia_push():
    """#99 despachador paso 3: sin fila de preferencias el push esta apagado por defecto y no se envia."""
    user_id = str(uuid.uuid4())
    h = Harness(now=DAYTIME, user_id=user_id, preferences=FakePreferences())
    event = _event(user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.rows[str(event.id)].status != "enviado"


@pytest.mark.asyncio
async def test_push_work_logs_falso_no_envia_aviso_de_turno():
    """#99 despachador paso 3: push_work_logs falso impide el aviso de turno (assigned) sin respaldo."""
    user_id = str(uuid.uuid4())
    h = Harness(now=DAYTIME, user_id=user_id, preferences=FakePreferences(_prefs(user_id, push_work_logs=False)))
    event = _event(user_id, kind=KIND_WORK_LOG_ASSIGNED)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.backup.sent == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_push_work_logs_falso_si_envia_la_difusion():
    """#99 despachador paso 3: push_work_logs falso no afecta a una difusion; push_broadcasts verdadero la envia."""
    user_id = str(uuid.uuid4())
    h = Harness(
        now=DAYTIME,
        user_id=user_id,
        preferences=FakePreferences(_prefs(user_id, push_work_logs=False, push_broadcasts=True)),
    )
    event = _event(user_id, kind=KIND_BROADCAST)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert len(h.sender.calls) == 1
    assert h.events.rows[str(event.id)].status == "enviado"


@pytest.mark.asyncio
async def test_push_broadcasts_falso_no_envia_la_difusion():
    """#99 despachador paso 3: push_broadcasts falso impide la difusion aunque push_work_logs sea verdadero."""
    user_id = str(uuid.uuid4())
    h = Harness(
        now=DAYTIME,
        user_id=user_id,
        preferences=FakePreferences(_prefs(user_id, push_work_logs=True, push_broadcasts=False)),
    )
    event = _event(user_id, kind=KIND_BROADCAST)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.rows[str(event.id)].status == "descartado"


# ---------------------------------------------------------------- despachador: horas de silencio (#99)


@pytest.mark.asyncio
async def test_dentro_de_silencio_no_envia_y_aplaza_hasta_el_fin():
    """#99 despachador paso 4: dentro de horas de silencio no se envia; queda pendiente con deliver_after = fin."""
    user_id = str(uuid.uuid4())
    h = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.deferred == [(str(event.id), QUIET_END)]
    assert h.events.rows[str(event.id)].status == "pendiente"


@pytest.mark.asyncio
async def test_fuera_de_silencio_envia():
    """#99 despachador paso 5: fuera de horas de silencio el aviso se envia con el comportamiento normal."""
    user_id = str(uuid.uuid4())
    h = Harness(now=DAYTIME, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert len(h.sender.calls) == 1
    assert h.events.rows[str(event.id)].status == "enviado"
    assert h.events.deferred == []


@pytest.mark.asyncio
async def test_aplazado_no_se_toca_antes_de_deliver_after():
    """#99 despachador paso 2: con deliver_after en el futuro el despachador no envia ni vuelve a aplazar."""
    user_id = str(uuid.uuid4())
    h = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id, quiet_hours=None)))
    event = _event(user_id, deliver_after=QUIET_END)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.deferred == []
    assert h.events.rows[str(event.id)].status == "pendiente"


@pytest.mark.asyncio
async def test_aplazado_se_envia_cuando_llega_deliver_after():
    """#99 despachador: un aviso aplazado se envia cuando now >= deliver_after y ya no hay silencio."""
    user_id = str(uuid.uuid4())
    h = Harness(now=QUIET_END, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id, deliver_after=QUIET_END)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert len(h.sender.calls) == 1
    assert h.events.rows[str(event.id)].status == "enviado"


@pytest.mark.asyncio
async def test_caducado_se_descarta_sin_enviar():
    """#99 despachador paso 1: con expires_at <= now el aviso se descarta (turno ya empezado) y no se envia."""
    user_id = str(uuid.uuid4())
    h = Harness(now=DAYTIME, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id, expires_at=DAYTIME)
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_caduca_en_silencio_se_descarta_sin_aplazar():
    """#99 despachador paso 4: si expires_at <= fin del silencio el aviso se descarta y no se aplaza."""
    user_id = str(uuid.uuid4())
    h = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id, expires_at=QUIET_END - timedelta(minutes=30))
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.sender.calls == []
    assert h.events.deferred == []
    assert h.events.rows[str(event.id)].status == "descartado"


@pytest.mark.asyncio
async def test_caduca_despues_del_silencio_se_aplaza():
    """#99 despachador paso 4: si expires_at es posterior al fin del silencio el aviso se aplaza hasta el fin."""
    user_id = str(uuid.uuid4())
    h = Harness(now=NOW, user_id=user_id, preferences=FakePreferences(_prefs(user_id)))
    event = _event(user_id, expires_at=QUIET_END + timedelta(hours=1))
    h.events.add(event)

    await h.use_case().execute([str(event.id)])

    assert h.events.deferred == [(str(event.id), QUIET_END)]
    assert h.events.rows[str(event.id)].status == "pendiente"


# ---------------------------------------------------------------- dominio: horas de silencio (#99)


@pytest.mark.parametrize(
    "quiet_hours",
    [
        None,
        {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "00:00", "end": "23:59", "timezone": "UTC"},
    ],
    ids=["nulo", "cruza-medianoche", "limites-extremos"],
)
def test_validate_quiet_hours_acepta_valores_validos(quiet_hours):
    """#99 dominio validate_quiet_hours: nulo, horas HH:MM validas y zona IANA conocida no lanzan."""
    policy.validate_quiet_hours(quiet_hours)


@pytest.mark.parametrize(
    "quiet_hours",
    [
        {"start": "25:00", "end": "07:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "24:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "12:60", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00"},
        {"start": "23:00", "end": "07:00", "timezone": "Europe/Madrid", "extra": "x"},
        {"start": "08:00", "end": "08:00", "timezone": "Europe/Madrid"},
        {"start": "23:00", "end": "07:00", "timezone": "Mars/Olympus"},
    ],
    ids=["hora-25", "end-24", "minutos-60", "falta-timezone", "clave-extra", "start-igual-end", "zona-invalida"],
)
def test_validate_quiet_hours_rechaza_valores_invalidos(quiet_hours):
    """#99 dominio validate_quiet_hours: hora fuera de rango, claves que no son las tres, start == end o zona
    desconocida lanzan ValidationDomainException (422 en HTTP)."""
    with pytest.raises(ValidationDomainException):
        policy.validate_quiet_hours(quiet_hours)


def test_quiet_window_end_sin_quiet_hours_devuelve_none():
    """#99 dominio quiet_window_end: sin horas de silencio no hay ventana."""
    assert policy.quiet_window_end(NOW, None) is None


def test_quiet_window_end_cruza_medianoche_y_devuelve_el_fin_en_utc():
    """#99 dominio quiet_window_end: 23:00-07:00 Madrid a las 23:30 Madrid termina a las 07:00 Madrid (06:00 UTC)."""
    assert policy.quiet_window_end(NOW, QUIET_HOURS) == QUIET_END


def test_quiet_window_end_inicio_inclusivo():
    """#99 dominio quiet_window_end: el instante de inicio (23:00 Madrid) ya esta en silencio."""
    start_utc = datetime(2026, 12, 9, 22, 0, tzinfo=UTC)  # 23:00 Madrid

    assert policy.quiet_window_end(start_utc, QUIET_HOURS) == QUIET_END


def test_quiet_window_end_fin_exclusivo():
    """#99 dominio quiet_window_end: el instante de fin (07:00 Madrid) ya no esta en silencio."""
    end_utc = QUIET_END  # 07:00 Madrid

    assert policy.quiet_window_end(end_utc, QUIET_HOURS) is None


def test_quiet_window_end_justo_antes_del_inicio_no_esta_en_silencio():
    """#99 dominio quiet_window_end: 22:59 Madrid aun no esta en silencio."""
    before_utc = datetime(2026, 12, 9, 21, 59, tzinfo=UTC)  # 22:59 Madrid

    assert policy.quiet_window_end(before_utc, QUIET_HOURS) is None


def test_quiet_window_end_usa_la_zona_indicada_y_no_utc():
    """#99 dominio quiet_window_end: 22:00-06:00 en America/New_York (UTC-5 en diciembre) termina a las 11:00 UTC."""
    ny_hours = {"start": "22:00", "end": "06:00", "timezone": "America/New_York"}
    now_utc = datetime(2026, 12, 10, 3, 0, tzinfo=UTC)  # 22:00 en Nueva York

    assert policy.quiet_window_end(now_utc, ny_hours) == datetime(2026, 12, 10, 11, 0, tzinfo=UTC)


def test_quiet_window_end_dentro_de_ventana_sin_cruce_de_medianoche():
    """#99 dominio quiet_window_end: ventana 13:00-15:00 Madrid a las 14:00 Madrid termina a las 15:00 Madrid."""
    afternoon = {"start": "13:00", "end": "15:00", "timezone": "Europe/Madrid"}
    now_utc = datetime(2026, 12, 9, 13, 0, tzinfo=UTC)  # 14:00 Madrid

    assert policy.quiet_window_end(now_utc, afternoon) == datetime(2026, 12, 9, 14, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("kind", "field"),
    [
        (KIND_BROADCAST, "push_broadcasts"),
        (KIND_WORK_LOG_ASSIGNED, "push_work_logs"),
        (KIND_WORK_LOG_CHANGED, "push_work_logs"),
        ("work_log_cancelled", "push_work_logs"),
        ("work_log_reminder", "push_work_logs"),
    ],
    ids=["broadcast", "assigned", "changed", "cancelled", "reminder"],
)
def test_kind_preference_field_asigna_cada_tipo_a_su_interruptor(kind, field):
    """#99 dominio kind_preference_field: difusiones usan push_broadcasts; avisos de turno usan push_work_logs."""
    assert policy.kind_preference_field(kind) == field


# ---------------------------------------------------------------- recordatorio de turno (#99)


class FakeWorkLogSource:
    """Fuente de turnos: solo devuelve los turnos cuyo inicio cae en el intervalo pedido (inclusive)."""

    def __init__(self, *upcoming):
        self.upcoming = list(upcoming)
        self.calls: list[tuple[datetime, datetime]] = []

    async def list_starting_between(self, start_utc: datetime, end_utc: datetime) -> list:
        self.calls.append((start_utc, end_utc))
        return [row for row in self.upcoming if start_utc <= row.starts_at_utc <= end_utc]


class FakeReminderEvents:
    def __init__(self):
        self.rows: list[NotificationEvent] = []

    async def add_all(self, events: list[NotificationEvent]) -> None:
        self.rows.extend(events)

    async def reminder_exists(self, company_id: str, user_id: str, expires_at: datetime) -> bool:
        return any(
            row.kind == "work_log_reminder"
            and row.company_id == str(company_id)
            and row.target_user_id == str(user_id)
            and row.expires_at == expires_at
            for row in self.rows
        )


class FakeModuleGuard:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled

    async def company_has_push_module(self, company_id: str) -> bool:
        return self.enabled


class FakeCompanySettings:
    def __init__(self, mode: str = "automatico"):
        self.mode = mode

    async def get(self, company_id: str):
        return CompanyNotificationSettings(company_id=str(company_id), mode=self.mode)


def _upcoming(user_id: str, starts_at: datetime):
    return SimpleNamespace(
        company_id=COMPANY_ID,
        company_name="Escuela Norte",
        user_id=user_id,
        work_type="particular",
        starts_at_utc=starts_at,
    )


class FakeCompanyRepo:
    def __init__(self, is_active: bool = True):
        self.is_active = is_active

    async def get_by_id(self, company_id: str):
        return SimpleNamespace(id=str(company_id), name="Escuela Norte", is_active=self.is_active)


def _reminder_use_case(*, source, preferences, events, module_guard=None, settings=None, company_repo=None):
    from src.push.application.use_cases.generate_work_log_reminders import GenerateWorkLogRemindersUseCase

    return GenerateWorkLogRemindersUseCase(
        company_repo=company_repo or FakeCompanyRepo(),
        source=source,
        preferences=preferences,
        events=events,
        settings=settings or FakeCompanySettings(),
        module_guard=module_guard or FakeModuleGuard(),
        now=lambda: NOW,
    )


@pytest.mark.asyncio
async def test_turno_en_60_minutos_genera_recordatorio_con_los_campos_del_contrato():
    """#99 recordatorio: turno que empieza dentro de 60 min con push activo genera work_log_reminder pendiente."""
    user_id = str(uuid.uuid4())
    starts = NOW + timedelta(minutes=60)
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, starts))
    use_case = _reminder_use_case(
        source=source, preferences=FakePreferences(_prefs(user_id)), events=events
    )

    ids = await use_case.execute()

    assert len(ids) == 1
    assert len(events.rows) == 1
    event = events.rows[0]
    assert event.kind == "work_log_reminder"
    assert event.status == "pendiente"
    assert event.target_user_id == user_id
    assert event.company_id == COMPANY_ID
    assert event.expires_at == starts
    assert event.url == policy.WORK_LOG_NOTIFICATION_URL
    assert event.created_by is None
    assert event.title == "Recordatorio de turno"
    assert event.body == "Tu turno empieza en 60 minutos."


@pytest.mark.asyncio
async def test_repetir_la_ejecucion_no_duplica_el_recordatorio():
    """#99 recordatorio: ejecutar dos veces no duplica el recordatorio (reminder_exists)."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(source=source, preferences=FakePreferences(_prefs(user_id)), events=events)

    first = await use_case.execute()
    second = await use_case.execute()

    assert len(first) == 1
    assert second == []
    assert len(events.rows) == 1


@pytest.mark.asyncio
async def test_sin_push_work_logs_no_genera_recordatorio():
    """#99 recordatorio: con push_work_logs falso no se genera recordatorio."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(
        source=source, preferences=FakePreferences(_prefs(user_id, push_work_logs=False)), events=events
    )

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_sin_push_enabled_no_genera_recordatorio():
    """#99 recordatorio: con push_enabled falso no se genera recordatorio."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(
        source=source, preferences=FakePreferences(_prefs(user_id, push_enabled=False)), events=events
    )

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_sin_fila_de_preferencias_no_genera_recordatorio():
    """#99 recordatorio: sin fila de preferencias el push esta apagado y no se genera recordatorio."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(source=source, preferences=FakePreferences(), events=events)

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_turno_en_90_minutos_no_genera_recordatorio():
    """#99 recordatorio: un turno que empieza fuera de la ventana de 60 min no genera recordatorio."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=90)))
    use_case = _reminder_use_case(source=source, preferences=FakePreferences(_prefs(user_id)), events=events)

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_turno_cancelado_no_genera_recordatorio():
    """#99 recordatorio: un turno cancelado o borrado no aparece en la fuente y no genera recordatorio."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource()  # el turno cancelado ya no existe en la fuente
    use_case = _reminder_use_case(source=source, preferences=FakePreferences(_prefs(user_id)), events=events)

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_empresa_en_modo_manual_no_genera_recordatorio():
    """#99 recordatorio: la empresa debe estar en modo automatico para generar recordatorios."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(
        source=source,
        preferences=FakePreferences(_prefs(user_id)),
        events=events,
        settings=FakeCompanySettings(mode="manual"),
    )

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_sin_modulo_push_no_genera_recordatorio():
    """#99 recordatorio: sin el modulo push_notifications vigente no se generan recordatorios."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(
        source=source,
        preferences=FakePreferences(_prefs(user_id)),
        events=events,
        module_guard=FakeModuleGuard(enabled=False),
    )

    assert await use_case.execute() == []
    assert events.rows == []


@pytest.mark.asyncio
async def test_empresa_suspendida_no_genera_recordatorio():
    """#99 recordatorio (R-ACC-19): una empresa suspendida no genera recordatorios (no hay actor PA)."""
    user_id = str(uuid.uuid4())
    events = FakeReminderEvents()
    source = FakeWorkLogSource(_upcoming(user_id, NOW + timedelta(minutes=60)))
    use_case = _reminder_use_case(
        source=source,
        preferences=FakePreferences(_prefs(user_id)),
        events=events,
        company_repo=FakeCompanyRepo(is_active=False),
    )

    assert await use_case.execute() == []
    assert events.rows == []


# ---------------------------------------------------------------- consentimiento (#99)


class FakePreferencesStore:
    def __init__(self, stored=None):
        self.stored = stored
        self.saved: list = []

    async def get(self, company_id: str, user_id: str):
        return self.stored

    async def save(self, preferences):
        self.stored = preferences
        self.saved.append(preferences)
        return preferences


def _save_use_case(store: FakePreferencesStore):
    from src.push.application.use_cases.save_push_preferences import SavePushPreferencesUseCase

    return SavePushPreferencesUseCase(preferences=store, now=lambda: NOW)


_OLD_CONSENT = datetime(2026, 1, 15, 9, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_activar_desde_falso_registra_consent_at():
    """#99 consentimiento: pasar push_enabled de falso a verdadero fija consent_at al instante del cambio."""
    user_id = str(uuid.uuid4())
    store = FakePreferencesStore(stored=None)

    saved = await _save_use_case(store).execute(
        company_id=COMPANY_ID,
        user_id=user_id,
        push_enabled=True,
        push_work_logs=True,
        push_broadcasts=True,
        quiet_hours=QUIET_HOURS,
    )

    assert saved.consent_at == NOW
    assert saved.consent_revoked_at is None
    assert store.saved[-1].consent_at == NOW


@pytest.mark.asyncio
async def test_reactivar_conserva_consent_revoked_at_y_renueva_consent_at():
    """#99 consentimiento: al reactivar, consent_at pasa al nuevo consentimiento y consent_revoked_at se conserva."""
    user_id = str(uuid.uuid4())
    store = FakePreferencesStore(
        stored=_prefs(user_id, push_enabled=False, consent_at=_OLD_CONSENT, consent_revoked_at=_OLD_CONSENT)
    )

    saved = await _save_use_case(store).execute(
        company_id=COMPANY_ID,
        user_id=user_id,
        push_enabled=True,
        push_work_logs=True,
        push_broadcasts=True,
        quiet_hours=QUIET_HOURS,
    )

    assert saved.consent_at == NOW
    assert saved.consent_revoked_at == _OLD_CONSENT


@pytest.mark.asyncio
async def test_activar_otra_vez_conserva_el_consent_at_anterior():
    """#99 consentimiento: si push_enabled ya era verdadero, consent_at no cambia."""
    user_id = str(uuid.uuid4())
    store = FakePreferencesStore(stored=_prefs(user_id, consent_at=_OLD_CONSENT))

    saved = await _save_use_case(store).execute(
        company_id=COMPANY_ID,
        user_id=user_id,
        push_enabled=True,
        push_work_logs=True,
        push_broadcasts=True,
        quiet_hours=QUIET_HOURS,
    )

    assert saved.consent_at == _OLD_CONSENT


@pytest.mark.asyncio
async def test_desactivar_registra_consent_revoked_at_y_conserva_consent_at():
    """#99 consentimiento: pasar de verdadero a falso fija consent_revoked_at y conserva consent_at."""
    user_id = str(uuid.uuid4())
    store = FakePreferencesStore(stored=_prefs(user_id, consent_at=_OLD_CONSENT))

    saved = await _save_use_case(store).execute(
        company_id=COMPANY_ID,
        user_id=user_id,
        push_enabled=False,
        push_work_logs=True,
        push_broadcasts=True,
        quiet_hours=QUIET_HOURS,
    )

    assert saved.consent_revoked_at == NOW
    assert saved.consent_at == _OLD_CONSENT
