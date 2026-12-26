"""Despacho de avisos de plataforma para el PA (issue #467, seccion 3.2) con dobles en memoria.

No hay BD ni servicios push: repositorios, emisor, correo y reloj se sustituyen. El camino de empresa
(company_id no nulo) debe seguir igual; los dobles de preferencias de empresa fallan si se consultan desde un aviso
de plataforma.

Reglas: #467 seccion 3.2 (estado final, canales push y correo, horas de silencio solo en P2/P3, categorias,
P2 operativo por correo solo si no hubo push); #97 (reintentos, 404/410 sin reintento, respaldo por correo).
"""

import dataclasses
import logging
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from src.push.application.use_cases.dispatch_notification import DispatchNotificationUseCase
from src.push.domain.entities.notification_event import (
    KIND_WORK_LOG_ASSIGNED,
    STATUS_DISCARDED,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_SENT,
    NotificationEvent,
)
from src.push.domain.entities.push_preferences import PushPreferences
from src.push.domain.ports.push_sender_port import PushSenderPort, PushSendError, PushSubscriptionGoneError

NOW = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)  # 13:00 en Europe/Madrid
COMPANY_ID = str(uuid.uuid4())
QUIET_ALL_DAY = {"start": "00:00", "end": "23:59", "timezone": "Europe/Madrid"}
PA_KINDS_P1 = "pa_verification_email_failed"
PA_KIND_P2_SUPPORT = "pa_support_report_created"
PA_KIND_P2_OPERATIONAL = "pa_company_push_failures"
PA_KIND_P3 = "pa_user_registered"


# ---------------------------------------------------------------- dobles en memoria


class FakeEvents:
    def __init__(self):
        self.rows: dict[str, NotificationEvent] = {}
        self.deferred: list[tuple[str, datetime]] = []

    def add(self, event: NotificationEvent) -> None:
        self.rows[str(event.id)] = event

    async def get_by_id(self, event_id: str):
        return self.rows.get(str(event_id))

    async def rollback(self) -> None:
        """Doble sin transaccion real: no hay nada que revertir."""

    async def mark_status(self, event_id: str, status: str, at: datetime | None = None) -> None:
        changes = {"status": status}
        if at is not None:
            changes["sent_at"] = at
        self.rows[str(event_id)] = dataclasses.replace(self.rows[str(event_id)], **changes)

    async def increment_attempts(self, event_id: str) -> int:
        row = self.rows[str(event_id)]
        self.rows[str(event_id)] = dataclasses.replace(row, attempts=row.attempts + 1)
        return row.attempts + 1

    async def defer(self, event_id: str, deliver_after: datetime) -> None:
        self.deferred.append((str(event_id), deliver_after))

    async def delete_older_than(self, cutoff: datetime, limit: int) -> int:
        return 0

    def status_of(self, event_id: str) -> str:
        return self.rows[str(event_id)].status


class FailingCompanyPreferences:
    """Preferencias de empresa: un aviso de plataforma no debe consultarlas nunca."""

    async def get(self, company_id: str, user_id: str):
        raise AssertionError("un aviso de plataforma no debe consultar push_preferences de empresa")

    async def save(self, preferences):
        raise AssertionError("un aviso de plataforma no debe guardar push_preferences de empresa")


class FailingSettings:
    async def get(self, company_id: str):
        raise AssertionError("un aviso de plataforma no debe consultar los ajustes de empresa")


class FakeAdminPreferences:
    def __init__(self, by_user: dict | None = None):
        self.by_user = dict(by_user or {})
        self.calls: list[str] = []

    async def get(self, user_id: str):
        self.calls.append(user_id)
        return self.by_user.get(str(user_id))

    async def save(self, preferences):
        self.by_user[preferences.user_id] = preferences
        return preferences


class FakeSubscriptions:
    def __init__(self, rows: list[dict] | None = None):
        self.rows = list(rows or [])
        self.successes: list[str] = []
        self.disabled: list[str] = []

    async def list_active_by_user(self, user_id: str) -> list:
        return [SimpleNamespace(**row) for row in self.rows if row["user_id"] == user_id and row["active"]]

    async def mark_success(self, subscription_id: str, at: datetime) -> None:
        self.successes.append(subscription_id)

    async def mark_disabled(self, subscription_id: str, at: datetime) -> None:
        self.disabled.append(subscription_id)
        for row in self.rows:
            if row["id"] == subscription_id:
                row["active"] = False


class ScriptedSender(PushSenderPort):
    """Emisor falso: por endpoint, una lista de resultados ("ok" o una excepcion) que se consume en orden."""

    def __init__(self, scripts: dict[str, list] | None = None):
        self.scripts = {key: list(value) for key, value in (scripts or {}).items()}
        self.calls: list[str] = []

    async def send(self, subscription, payload: dict) -> None:
        self.calls.append(subscription.endpoint)
        queue = self.scripts.get(subscription.endpoint)
        outcome = queue.pop(0) if queue else "ok"
        if outcome != "ok":
            raise outcome


class FakeBackupEmail:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls: list[tuple[tuple, dict]] = []

    async def send_notification(self, *args, **kwargs) -> None:
        self.calls.append((args, kwargs))
        if self.error is not None:
            raise self.error

    @property
    def sent(self) -> list[tuple]:
        return [args for args, _ in self.calls]


async def _no_sleep(seconds: float) -> None:
    return None


def _event(kind: str, *, company_id: str | None = None, user_id: str | None = None) -> NotificationEvent:
    from src.push.domain.admin_notification_policy import build_admin_payload

    if company_id is None:
        payload = build_admin_payload(kind, 2)
    else:
        payload = {"title": "Aviso de turno", "body": "Texto fijo de prueba.", "url": "/list"}
    return NotificationEvent(
        id=str(uuid.uuid4()),
        company_id=company_id,
        kind=kind,
        target_user_id=user_id or str(uuid.uuid4()),
        title=payload["title"],
        body=payload["body"],
        url=payload["url"],
        created_by=None,
        created_at=NOW,
        sent_at=None,
        status=STATUS_PENDING,
        attempts=0,
    )


def _sub(user_id: str, *, active: bool = True, endpoint: str | None = None) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "endpoint": endpoint or f"https://push.example.test/send/{uuid.uuid4().hex}",
        "active": active,
    }


def _prefs(user_id: str, **overrides) -> object:
    from src.push.domain.entities.admin_notification_preferences import AdminNotificationPreferences

    return AdminNotificationPreferences(user_id=user_id, **overrides)


async def _run(
    kind: str,
    *,
    admin_prefs: FakeAdminPreferences | None = None,
    subs: FakeSubscriptions | None = None,
    sender: ScriptedSender | None = None,
    email: FakeBackupEmail | None = None,
    user_id: str | None = None,
):
    """Ejecuta el despacho de un aviso de plataforma y devuelve los dobles y el aviso para inspeccion."""
    events = FakeEvents()
    event = _event(kind, user_id=user_id)
    events.add(event)
    doubles = SimpleNamespace(
        events=events,
        subs=subs or FakeSubscriptions(),
        sender=sender or ScriptedSender(),
        email=email or FakeBackupEmail(),
        admin_prefs=admin_prefs or FakeAdminPreferences(),
        event=event,
    )
    use_case = DispatchNotificationUseCase(
        events=events,
        settings=FailingSettings(),
        subscriptions=doubles.subs,
        sender=doubles.sender,
        backup_email=doubles.email,
        preferences=FailingCompanyPreferences(),
        now=lambda: NOW,
        sleep=_no_sleep,
        admin_preferences=doubles.admin_prefs,
    )
    await use_case.execute([str(event.id)])
    return doubles


# --- Aislamiento del camino de plataforma ---


async def test_evento_de_plataforma_no_consulta_preferencias_ni_ajustes_de_empresa():
    """#467 seccion 3.2: company_id None no toca push_preferences ni ajustes de empresa (los dobles fallarian)."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, subs=subs, user_id=user)

    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT
    assert admin.calls == [user]


# --- Sin preferencias y sin push ---


async def test_sin_fila_de_preferencias_no_envia_push():
    """#467 seccion 3.2: sin fila de prefs el push del PA no se envia aunque haya suscripciones activas."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()

    doubles = await _run(PA_KIND_P2_SUPPORT, subs=subs, sender=sender, user_id=user)

    assert sender.calls == []
    assert subs.successes == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


async def test_p3_con_push_apagado_se_descarta_sin_correo():
    """#467 seccion 3.2: un P3 de registros con push apagado no genera correo y queda descartado."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=False)})

    doubles = await _run(PA_KIND_P3, admin_prefs=admin, user_id=user)

    assert doubles.email.calls == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


async def test_operacional_p1_sin_prefs_envia_correo_con_etiqueta_del_panel():
    """#467 seccion 3.2: P1 operativo sin prefs va por correo con action_label "Ver en el panel" y queda enviado."""
    user = str(uuid.uuid4())

    doubles = await _run(PA_KINDS_P1, user_id=user)

    assert len(doubles.email.calls) == 1
    args, kwargs = doubles.email.calls[0]
    assert args[0] == user
    assert kwargs.get("action_label") == "Ver en el panel"
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


# --- Push a todas las suscripciones ---


async def test_envia_a_todas_las_suscripciones_activas_y_omite_las_inactivas():
    """#467 seccion 3.2: el push llega a cada suscripcion activa del PA; las inactivas se ignoran."""
    user = str(uuid.uuid4())
    rows = [_sub(user), _sub(user), _sub(user), _sub(user, active=False)]
    subs = FakeSubscriptions(rows)
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    active_endpoints = [row["endpoint"] for row in rows if row["active"]]
    assert sorted(sender.calls) == sorted(active_endpoints)
    assert len(subs.successes) == 3
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


# --- Horas de silencio ---


@pytest.mark.parametrize("kind", [PA_KIND_P2_SUPPORT, PA_KIND_P3])
async def test_horas_de_silencio_difieren_p2_y_p3_sin_enviar_ni_correo(kind):
    """#467 seccion 3.2: en P2/P3 dentro de la ventana de silencio se aplaza (defer) sin push ni correo."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, quiet_hours=QUIET_ALL_DAY)})

    doubles = await _run(kind, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert sender.calls == []
    assert doubles.email.calls == []
    assert len(doubles.events.deferred) == 1
    event_id, deliver_after = doubles.events.deferred[0]
    assert event_id == str(doubles.event.id)
    assert deliver_after > NOW
    assert doubles.events.status_of(doubles.event.id) == STATUS_PENDING


async def test_horas_de_silencio_se_ignoran_en_p1():
    """#467 seccion 3.2: un P1 se envia aunque la ventana de silencio este activa."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, quiet_hours=QUIET_ALL_DAY)})

    doubles = await _run(PA_KINDS_P1, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert len(sender.calls) == 1
    assert doubles.events.deferred == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


@pytest.mark.parametrize("kind", ["pa_redis_unavailable", "pa_notification_queue_backlog", "pa_push_loop_failing"])
async def test_horas_de_silencio_se_ignoran_en_los_p1_operativos(kind):
    """#471 / #467 seccion 3.2: los avisos operativos P1 se envian dentro de la ventana de silencio."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, quiet_hours=QUIET_ALL_DAY)})

    doubles = await _run(kind, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert len(sender.calls) == 1
    assert doubles.events.deferred == []


async def test_horas_de_silencio_aplazan_los_fallos_push_de_empresa():
    """#471 / #467 seccion 3.2: pa_company_push_failures es P2 y no se salta el silencio."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, quiet_hours=QUIET_ALL_DAY)})

    doubles = await _run(PA_KIND_P2_OPERATIONAL, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert sender.calls == []
    assert doubles.email.calls == []
    assert len(doubles.events.deferred) == 1
    assert doubles.events.status_of(doubles.event.id) == STATUS_PENDING


# --- Categorias apagadas ---


@pytest.mark.parametrize(
    ("kind", "flag"),
    [
        (PA_KIND_P2_SUPPORT, "push_support_reports"),
        (PA_KIND_P3, "push_registrations"),
        (PA_KIND_P2_OPERATIONAL, "push_operational_alerts"),
    ],
)
async def test_categoria_apagada_no_envia_push(kind, flag):
    """#467 seccion 3.2: el interruptor de la categoria del kind impide el push, aunque el maestro este activo."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    sender = ScriptedSender()
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, **{flag: False})})

    await _run(kind, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert sender.calls == []
    assert subs.successes == []


# --- Correo tras push en P2 operativo ---


async def test_p2_operativo_entregado_por_push_no_manda_correo():
    """#467 seccion 3.2: un P2 operativo entregado por push no genera correo."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, email_operational_alerts=True)})

    doubles = await _run(PA_KIND_P2_OPERATIONAL, admin_prefs=admin, subs=subs, user_id=user)

    assert doubles.email.calls == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


async def test_p2_operativo_no_entregado_manda_correo():
    """#467 seccion 3.2: un P2 operativo sin entrega push cae al correo y el aviso queda enviado."""
    user = str(uuid.uuid4())
    endpoint = "https://push.example.test/send/fallido"
    subs = FakeSubscriptions([_sub(user, endpoint=endpoint)])
    sender = ScriptedSender({endpoint: [PushSendError("temporal")] * 3})
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, email_operational_alerts=True)})

    doubles = await _run(PA_KIND_P2_OPERATIONAL, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert len(doubles.email.calls) == 1
    assert doubles.email.calls[0][1].get("action_label") == "Ver en el panel"
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


async def test_p2_operativo_sin_suscripciones_manda_correo():
    """#467 seccion 3.2: sin suscripciones activas no hay entrega push y el P2 operativo va por correo."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True, email_operational_alerts=True)})

    doubles = await _run(PA_KIND_P2_OPERATIONAL, admin_prefs=admin, user_id=user)

    assert len(doubles.email.calls) == 1
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


async def test_email_operational_alerts_apagado_no_manda_correo_p1():
    """#467 seccion 3.2: con email_operational_alerts False un P1 no genera correo y queda descartado."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=False, email_operational_alerts=False)})

    doubles = await _run(PA_KINDS_P1, admin_prefs=admin, user_id=user)

    assert doubles.email.calls == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


async def test_email_operational_alerts_apagado_no_manda_correo_p2():
    """#467 seccion 3.2: con email_operational_alerts False un P2 sin entrega push no genera correo."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=False, email_operational_alerts=False)})

    doubles = await _run(PA_KIND_P2_OPERATIONAL, admin_prefs=admin, user_id=user)

    assert doubles.email.calls == []
    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


async def test_fallo_del_correo_no_se_propaga_y_queda_fallido(caplog):
    """#467 seccion 3.2: un error del correo se registra y no sale del despacho; el aviso queda fallido."""
    user = str(uuid.uuid4())
    email = FakeBackupEmail(error=RuntimeError("smtp caido"))

    with caplog.at_level(logging.DEBUG):
        doubles = await _run(PA_KINDS_P1, email=email, user_id=user)

    assert len(email.calls) == 1
    assert doubles.events.status_of(doubles.event.id) == STATUS_FAILED
    assert any(record.levelno >= logging.ERROR for record in caplog.records)


async def test_pa_verification_email_failed_con_push_entregado_y_correo_fallido_queda_enviado():
    """#471: el P1 de fallo de verificacion entregado por push queda enviado aunque el correo de respaldo falle."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})
    email = FakeBackupEmail(error=RuntimeError("smtp caido"))

    doubles = await _run(PA_KINDS_P1, admin_prefs=admin, subs=subs, email=email, user_id=user)

    assert len(email.calls) == 1
    assert doubles.events.status_of(doubles.event.id) == STATUS_SENT


# --- Estados finales ---


async def test_estado_enviado_con_sent_at_si_entrega_el_push():
    """#467 seccion 3.2: entrega por push -> estado enviado con sent_at igual al instante del despacho."""
    user = str(uuid.uuid4())
    subs = FakeSubscriptions([_sub(user)])
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, subs=subs, user_id=user)

    row = doubles.events.rows[str(doubles.event.id)]
    assert row.status == STATUS_SENT
    assert row.sent_at == NOW


async def test_estado_fallido_si_alguna_suscripcion_falla_y_no_hay_correo():
    """#467 seccion 3.2: fallo de push sin correo aplicable -> fallido."""
    user = str(uuid.uuid4())
    endpoint = "https://push.example.test/send/caido"
    subs = FakeSubscriptions([_sub(user, endpoint=endpoint)])
    sender = ScriptedSender({endpoint: [PushSendError("temporal")] * 3})
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert doubles.events.status_of(doubles.event.id) == STATUS_FAILED


async def test_estado_descartado_sin_suscripciones_ni_correo():
    """#467 seccion 3.2: sin suscripciones activas y sin correo aplicable -> descartado."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, user_id=user)

    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


async def test_suscripcion_gone_se_da_de_baja_sin_reintento():
    """#467 seccion 3.2 / #97: un 410 da de baja la suscripcion sin reintentos y no cuenta como fallo."""
    user = str(uuid.uuid4())
    endpoint = "https://push.example.test/send/gone"
    row = _sub(user, endpoint=endpoint)
    subs = FakeSubscriptions([row])
    sender = ScriptedSender({endpoint: [PushSubscriptionGoneError("410")]})
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})

    doubles = await _run(PA_KIND_P2_SUPPORT, admin_prefs=admin, subs=subs, sender=sender, user_id=user)

    assert subs.disabled == [row["id"]]
    assert sender.calls == [endpoint]
    assert doubles.events.status_of(doubles.event.id) == STATUS_DISCARDED


# --- Camino de empresa sin cambios ---


async def test_camino_de_empresa_no_consulta_preferencias_de_plataforma_y_usa_firma_sin_etiqueta():
    """#467 seccion 3.2: un aviso con company_id sigue el camino de empresa; el correo de respaldo no lleva etiqueta."""
    user = str(uuid.uuid4())
    admin = FakeAdminPreferences({user: _prefs(user, push_enabled=True)})
    email = FakeBackupEmail()
    events = FakeEvents()
    event = _event(KIND_WORK_LOG_ASSIGNED, company_id=COMPANY_ID, user_id=user)
    events.add(event)

    class CompanySettings:
        async def get(self, company_id: str):
            return SimpleNamespace(company_id=company_id, mode="automatico", email_fallback=True, templates={})

    class CompanyPreferences:
        async def get(self, company_id: str, user_id: str):
            return PushPreferences(company_id=company_id, user_id=user_id, push_enabled=False)

        async def save(self, preferences):
            return preferences

    use_case = DispatchNotificationUseCase(
        events=events,
        settings=CompanySettings(),
        subscriptions=FakeSubscriptions(),
        sender=ScriptedSender(),
        backup_email=email,
        preferences=CompanyPreferences(),
        now=lambda: NOW,
        sleep=_no_sleep,
        admin_preferences=admin,
    )

    await use_case.execute([str(event.id)])

    assert admin.calls == []
    assert email.calls == [((user, event), {})]
    assert events.status_of(event.id) == STATUS_SENT
