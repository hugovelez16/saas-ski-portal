"""Infraestructura de avisos de plataforma (issue #467, seccion 4) sobre SQLite en memoria.

Cubre: destinatarios PA activos, persistencia de avisos sin empresa (company_id NULL), contadores por empresa que
no cambian con avisos de plataforma, y el paso de la etiqueta del boton al correo. El correo nunca sale de verdad:
FastMail.send_message y email_utils.send_work_log_notification_email se sustituyen por dobles.

Reglas: #467 seccion 4 (company_id nullable; SqlAlchemyPlatformAdminRecipients solo admins activos), seccion 6
(los contadores de /notification-stats no cambian por avisos con company_id NULL), #97 (EmailBackupSender).
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import email_utils
import models
import pytest
from src.push.domain.entities.notification_event import STATUS_PENDING, NotificationEvent
from src.push.infrastructure.backup_email_sender import EmailBackupSender
from src.push.infrastructure.notification_event_repository import SqlAlchemyNotificationEventRepository
from src.push.infrastructure.notification_stats_repository import SqlAlchemyNotificationStatsRepository

from tests.factories import make_company, make_user

NOW = datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
START = datetime(2026, 12, 1, tzinfo=UTC)
END = datetime(2027, 1, 1, tzinfo=UTC)
IN_RANGE = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
ACTION_LABEL = "Ver en el panel"


def _platform_event(target_user_id: str, *, created_at: datetime = NOW) -> NotificationEvent:
    return NotificationEvent(
        id=str(uuid.uuid4()),
        company_id=None,
        kind="pa_verification_email_failed",
        target_user_id=target_user_id,
        title="Fallo enviando correo de verificacion",
        body="No se pudo enviar un correo de verificacion o reenvio. Revisa la configuracion SMTP.",
        url="/admin/users",
        created_by=None,
        created_at=created_at,
        sent_at=None,
        status=STATUS_PENDING,
        attempts=0,
    )


def _label_of(call) -> str | None:
    """Etiqueta del boton recibida por email_utils, sea por palabra clave o posicional (quinto argumento)."""
    if "action_label" in call.kwargs:
        return call.kwargs["action_label"]
    return call.args[4] if len(call.args) > 4 else None


# --- Destinatarios ---


async def test_destinatarios_son_solo_los_administradores_activos(db):
    """#467 seccion 4: list_active_admin_ids devuelve solo ids de admins activos, en texto."""
    from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients

    admin_a = make_user(db, role="admin")
    admin_b = make_user(db, role="admin")
    make_user(db, role="admin", is_active=False)
    make_user(db, role="user")
    make_user(db, role="user")

    ids = await SqlAlchemyPlatformAdminRecipients(db).list_active_admin_ids()

    assert sorted(ids) == sorted([str(admin_a.id), str(admin_b.id)])
    assert all(isinstance(value, str) for value in ids)


async def test_destinatarios_si_la_consulta_falla_hace_rollback_y_relanza():
    """#469: la sesion no puede quedar abortada en PostgreSQL; la excepcion llega al caso de uso."""
    from src.push.infrastructure.platform_admin_recipients import SqlAlchemyPlatformAdminRecipients

    session = MagicMock()
    session.query.side_effect = RuntimeError("consulta fallida")

    with pytest.raises(RuntimeError, match="consulta fallida"):
        await SqlAlchemyPlatformAdminRecipients(session).list_active_admin_ids()

    session.rollback.assert_called_once_with()


# --- Persistencia de avisos sin empresa ---


async def test_repositorio_guarda_y_lee_un_aviso_sin_empresa(db):
    """#467 seccion 4: un aviso con company_id None se guarda como NULL y se lee de vuelta con company_id None."""
    admin = make_user(db, role="admin")
    event = _platform_event(str(admin.id))
    repo = SqlAlchemyNotificationEventRepository(db)

    await repo.add_all([event])
    loaded = await repo.get_by_id(event.id)

    assert loaded is not None
    assert loaded.company_id is None
    assert loaded.target_user_id == str(admin.id)
    assert loaded.kind == "pa_verification_email_failed"
    assert loaded.status == STATUS_PENDING


# --- Contadores por empresa ---


async def test_contadores_de_empresa_no_cambian_con_avisos_de_plataforma(db):
    """#467 seccion 6: los contadores de una empresa no varian al anadir avisos con company_id NULL en el rango."""
    company = make_company(db, name="Escuela Norte")
    target = make_user(db)
    admin = make_user(db, role="admin")
    for status in ("enviado", "enviado", "fallido"):
        db.add(
            models.NotificationEvent(
                company_id=company.id,
                kind="work_log_assigned",
                target_user_id=target.id,
                title="Nuevo turno",
                body="Tienes un turno",
                url="/list",
                status=status,
                created_at=IN_RANGE,
            )
        )
    db.commit()
    stats = SqlAlchemyNotificationStatsRepository(db)

    def _snapshot(rows):
        return sorted((row.status, row.kind, row.total) for row in rows)

    before = _snapshot(await stats.count_events_by_status_and_kind(str(company.id), START, END))
    for _ in range(3):
        db.add(
            models.NotificationEvent(
                company_id=None,
                kind="pa_verification_email_failed",
                target_user_id=admin.id,
                title="Fallo",
                body="Cuerpo",
                url="/admin/users",
                status="enviado",
                created_at=IN_RANGE,
            )
        )
    db.commit()
    after = _snapshot(await stats.count_events_by_status_and_kind(str(company.id), START, END))

    assert before == [("enviado", "work_log_assigned", 2), ("fallido", "work_log_assigned", 1)]
    assert after == before


# --- Correo: paso de la etiqueta ---


async def test_email_backup_pasa_la_etiqueta_del_panel_al_correo(db, monkeypatch):
    """#467 seccion 4: EmailBackupSender pasa action_label a send_work_log_notification_email."""
    admin = make_user(db, role="admin")
    mock = AsyncMock()
    monkeypatch.setattr(email_utils, "send_work_log_notification_email", mock)

    await EmailBackupSender(db).send_notification(
        str(admin.id), _platform_event(str(admin.id)), action_label=ACTION_LABEL
    )

    mock.assert_awaited_once()
    assert mock.await_args.args[0] == admin.email
    assert _label_of(mock.await_args) == ACTION_LABEL


async def test_email_backup_sin_etiqueta_usa_ver_turnos(db, monkeypatch):
    """#467 seccion 4 / #97: sin action_label el correo de respaldo conserva el texto "Ver turnos"."""
    target = make_user(db)
    mock = AsyncMock()
    monkeypatch.setattr(email_utils, "send_work_log_notification_email", mock)

    await EmailBackupSender(db).send_notification(str(target.id), _platform_event(str(target.id)))

    mock.assert_awaited_once()
    assert _label_of(mock.await_args) == "Ver turnos"


def _capture_mail(monkeypatch) -> list:
    """Sustituye FastMail.send_message por un doble que guarda los MessageSchema (no hay SMTP)."""
    captured: list = []

    async def _fake_send_message(self, message, template_name=None):
        captured.append(message)

    monkeypatch.setattr(email_utils.FastMail, "send_message", _fake_send_message)
    return captured


async def test_correo_pinta_el_texto_del_boton_recibido(monkeypatch):
    """#467 seccion 4: el boton del correo muestra el action_label recibido."""
    captured = _capture_mail(monkeypatch)

    await email_utils.send_work_log_notification_email(
        "admin@test.com", "Titulo", "Cuerpo", "/admin/users", action_label=ACTION_LABEL
    )

    assert len(captured) == 1
    assert f">{ACTION_LABEL}</a>" in captured[0].body


async def test_correo_sin_etiqueta_pinta_ver_turnos(monkeypatch):
    """#467 seccion 4 / #97: por defecto el boton del correo dice "Ver turnos"."""
    captured = _capture_mail(monkeypatch)

    await email_utils.send_work_log_notification_email("turnos@test.com", "Titulo", "Cuerpo", "/list")

    assert len(captured) == 1
    assert ">Ver turnos</a>" in captured[0].body


async def test_correo_escapa_la_etiqueta_del_boton(monkeypatch):
    """#467 seccion 4: el action_label se escapa en el HTML; no puede inyectar marcado."""
    captured = _capture_mail(monkeypatch)
    injected = "<b>x</b>"

    await email_utils.send_work_log_notification_email(
        "admin@test.com", "Titulo", "Cuerpo", "/admin/users", action_label=injected
    )

    body = captured[0].body
    assert injected not in body
    assert "&lt;b&gt;x&lt;/b&gt;" in body


@pytest.mark.parametrize("label", [ACTION_LABEL, "Ver turnos"])
async def test_etiqueta_llega_al_boton_sin_alterar_el_resto(monkeypatch, label):
    """#467 seccion 4: el titulo y el enlace siguen igual cualquiera que sea la etiqueta del boton."""
    captured = _capture_mail(monkeypatch)

    await email_utils.send_work_log_notification_email(
        "admin@test.com", "Titulo del aviso", "Cuerpo", "/admin/users", action_label=label
    )

    assert "Titulo del aviso" in captured[0].subject
    assert "/admin/users" in captured[0].body
