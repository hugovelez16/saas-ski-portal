"""Notificador de reportes de soporte a PA y correo (issue #469, seccion E) con BD SQLite y dobles de correo y cola.

El correo nunca sale: `email_utils.send_support_report_email` se sustituye por un doble que registra los
destinatarios. El encolado del push se sustituye por un doble que registra los argumentos.

Reglas: #469 seccion E (correo programado antes que el push, destinatarios de correo = PA activos con email_support_reports no
desactivado + SUPPORT_EMAIL sin duplicados, correo programado en background y nunca durante notify, sin
destinatarios no se programa, fallos de push y de correo aislados y sin propagar, payload del push sin datos
del reporte).
"""

import logging
import uuid
from datetime import UTC, datetime

import email_utils
import models
import pytest
from fastapi import BackgroundTasks
from src.support.domain.entities.support_report import SupportReport
from src.support.infrastructure.platform_support_notifier import PlatformSupportNotifier

from tests.factories import make_user

REPORTER = "reporter@test.com"
KIND = "pa_support_report_created"


class FakeEnqueue:
    def __init__(self, error: Exception | None = None):
        self.calls: list[dict] = []
        self._error = error

    async def execute(self, **kwargs) -> list[str]:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return ["evento"]


@pytest.fixture
def sent(monkeypatch):
    """Doble de send_support_report_email: registra (report, reporter_email, recipients)."""
    calls: list[tuple] = []

    async def _recording_send(report, reporter_email, recipients=None):
        calls.append((report, reporter_email, recipients))

    monkeypatch.setattr(email_utils, "send_support_report_email", _recording_send)
    return calls


def _report() -> SupportReport:
    return SupportReport(
        id=str(uuid.uuid4()),
        user_id=str(uuid.uuid4()),
        company_id=None,
        type="manual",
        subject="Asunto confidencial",
        description="Descripcion confidencial",
        url="/jornadas",
        technical_detail=None,
        user_agent="test-agent",
        status="nuevo",
        created_at=datetime.now(UTC),
    )


def _pa(db, *, email_support_reports: bool | None = None, is_active: bool = True) -> models.User:
    pa = make_user(db, role="admin", is_active=is_active)
    if email_support_reports is not None:
        db.add(models.AdminNotificationPreferences(user_id=pa.id, email_support_reports=email_support_reports))
        db.commit()
    return pa


def _notifier(db, enqueue: FakeEnqueue, background: BackgroundTasks) -> PlatformSupportNotifier:
    return PlatformSupportNotifier(db, enqueue, background)


# --- Push y destinatarios ---


async def test_push_se_encola_solo_con_el_tipo_sin_datos_del_reporte(db, sent):
    """#469 seccion E: el payload del push es solo el tipo; sin correo del reporter, asunto ni descripcion."""
    enqueue = FakeEnqueue()
    report = _report()

    await _notifier(db, enqueue, BackgroundTasks()).notify(report, REPORTER)

    assert enqueue.calls == [{"kind": KIND}]


async def test_el_correo_no_se_envia_durante_notify_sino_en_background(db, sent):
    """#469 seccion E: notify solo programa el envio; el correo sale al ejecutar las tareas en background."""
    _pa(db)
    background = BackgroundTasks()

    await _notifier(db, FakeEnqueue(), background).notify(_report(), REPORTER)

    assert sent == []
    assert len(background.tasks) == 1
    await background()
    assert len(sent) == 1


async def test_destinatarios_son_pa_activos_sin_desactivar_correo_mas_support_email(db, sent, monkeypatch):
    """#469 seccion E: PA sin fila de preferencias o con email_support_reports True, mas SUPPORT_EMAIL con espacios."""
    monkeypatch.setenv("SUPPORT_EMAIL", "  soporte@test.com  ")
    sin_fila = _pa(db)
    con_correo = _pa(db, email_support_reports=True)
    _pa(db, email_support_reports=False)
    _pa(db, is_active=False)
    make_user(db, role="user")
    background = BackgroundTasks()

    await _notifier(db, FakeEnqueue(), background).notify(_report(), REPORTER)
    await background()

    recipients = sent[0][2]
    assert sorted(recipients) == sorted([sin_fila.email, con_correo.email, "soporte@test.com"])


async def test_support_email_duplicado_de_un_pa_no_se_repite(db, sent, monkeypatch):
    """#469 seccion E: si SUPPORT_EMAIL coincide con el correo de un PA, aparece una sola vez."""
    pa = _pa(db)
    monkeypatch.setenv("SUPPORT_EMAIL", pa.email)
    background = BackgroundTasks()

    await _notifier(db, FakeEnqueue(), background).notify(_report(), REPORTER)
    await background()

    assert sent[0][2] == [pa.email]


async def test_sin_support_email_solo_van_los_pa(db, sent, monkeypatch):
    """#469 seccion E: sin SUPPORT_EMAIL (o vacia) los destinatarios son solo los PA elegibles."""
    monkeypatch.setenv("SUPPORT_EMAIL", "   ")
    pa = _pa(db)
    background = BackgroundTasks()

    await _notifier(db, FakeEnqueue(), background).notify(_report(), REPORTER)
    await background()

    assert sent[0][2] == [pa.email]


async def test_sin_destinatarios_no_programa_envio_y_avisa(db, sent, monkeypatch, caplog):
    """#469 seccion E: sin PA elegibles ni SUPPORT_EMAIL no se programa correo y se registra un warning."""
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)
    _pa(db, email_support_reports=False)
    _pa(db, is_active=False)
    background = BackgroundTasks()
    enqueue = FakeEnqueue()

    with caplog.at_level(logging.WARNING):
        await _notifier(db, enqueue, background).notify(_report(), REPORTER)

    assert background.tasks == []
    assert any(record.levelno == logging.WARNING for record in caplog.records)
    assert enqueue.calls == [{"kind": KIND}]


async def test_el_correo_se_programa_antes_que_el_despacho_push(db, sent):
    """#469 seccion E: las tareas corren en serie; el correo no espera a los reintentos del push."""
    _pa(db)
    background = BackgroundTasks()

    async def _push_dispatch():
        return None

    class QueueingEnqueue(FakeEnqueue):
        async def execute(self, **kwargs) -> list[str]:
            background.add_task(_push_dispatch)
            return await super().execute(**kwargs)

    await _notifier(db, QueueingEnqueue(), background).notify(_report(), REPORTER)

    assert [task.func.__name__ for task in background.tasks] == ["_send_support_email", "_push_dispatch"]


# --- Aislamiento de fallos ---


async def test_fallo_del_push_no_impide_el_correo_y_no_propaga(db, sent, monkeypatch):
    """#469 seccion E: si el encolado lanza, notify no propaga y el correo se programa igual."""
    monkeypatch.setenv("SUPPORT_EMAIL", "soporte@test.com")
    background = BackgroundTasks()

    await _notifier(db, FakeEnqueue(error=RuntimeError("cola caida")), background).notify(_report(), REPORTER)
    await background()

    assert len(sent) == 1
    assert sent[0][2] == ["soporte@test.com"]


async def test_fallo_del_correo_en_background_no_propaga(db, monkeypatch):
    """#469 seccion E: si el envio SMTP falla dentro de la tarea de background, no se propaga la excepcion."""
    monkeypatch.setenv("SUPPORT_EMAIL", "soporte@test.com")
    push = FakeEnqueue()

    async def _failing_send(report, reporter_email, recipients=None):
        raise RuntimeError("smtp caido")

    monkeypatch.setattr(email_utils, "send_support_report_email", _failing_send)
    background = BackgroundTasks()

    await _notifier(db, push, background).notify(_report(), REPORTER)
    await background()

    assert push.calls == [{"kind": KIND}]


async def test_sin_pa_ni_support_email_el_push_se_encola_igual(db, sent, monkeypatch):
    """#469 seccion E: sin destinatarios de ningun tipo el push sigue encolandose."""
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)
    enqueue = FakeEnqueue()

    await _notifier(db, enqueue, BackgroundTasks()).notify(_report(), REPORTER)

    assert enqueue.calls == [{"kind": KIND}]
    assert sent == []
