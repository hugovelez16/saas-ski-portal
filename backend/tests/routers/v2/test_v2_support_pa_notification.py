"""Aviso al PA y correo de `POST /v2/support/reports` con el notificador real (issue #469, seccion E).

A diferencia de test_v2_support.py, aqui no se sustituye get_support_notifier: se ejecuta el cableado real
(PlatformSupportNotifier). El correo se captura con un doble de email_utils.send_support_report_email.

Reglas: #469 seccion E (el reporte se crea aunque no haya PA o falle la cola; el push y el correo se
encolan con el destinatario correcto; PA con email_support_reports False no recibe correo).
"""

import email_utils
import models
import pytest
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue

from tests.factories import as_user, make_company, make_member, make_user

ENDPOINT = "/v2/support/reports"
KIND = "pa_support_report_created"


@pytest.fixture(autouse=True)
def sin_support_email(monkeypatch):
    """Sin SUPPORT_EMAIL del entorno: el unico destinatario de correo posible es un PA."""
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)


@pytest.fixture
def mail(monkeypatch):
    """Registra (report, reporter_email, recipients) de cada envio de correo de soporte."""
    calls: list[tuple] = []

    async def _recording_send(report, reporter_email, recipients=None):
        calls.append((report, reporter_email, recipients))

    monkeypatch.setattr(email_utils, "send_support_report_email", _recording_send)
    return calls


@pytest.fixture
def worker(db):
    company = make_company(db, name="Escuela Aviso Soporte")
    user = make_user(db)
    make_member(db, user, company, role="worker")
    return type("Worker", (), {"user": user, "company": company})()


def _manual() -> dict:
    return {
        "type": "manual",
        "subject": "No carga la jornada",
        "description": "Al abrir el parte aparece una pantalla en blanco.",
        "url": "/jornadas",
    }


def _push_events(db) -> list[models.NotificationEvent]:
    return db.query(models.NotificationEvent).filter_by(kind=KIND).all()


def test_reporte_con_pa_activo_crea_aviso_sin_empresa_y_correo_al_pa(client, db, worker, mail):
    """#469 seccion E: 201, 1 aviso pa_support_report_created sin empresa y el correo va al PA."""
    pa = make_user(db, role="admin")
    as_user(client, worker.user, worker.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    events = _push_events(db)
    assert len(events) == 1
    assert events[0].company_id is None
    assert events[0].target_user_id == pa.id
    assert len(mail) == 1
    assert pa.email in mail[0][2]


def test_pa_con_correo_de_soporte_desactivado_no_recibe_correo_pero_si_push(client, db, worker, mail):
    """#469 seccion E: email_support_reports False excluye al PA del correo; el aviso push se crea igual."""
    pa = make_user(db, role="admin")
    db.add(models.AdminNotificationPreferences(user_id=pa.id, email_support_reports=False))
    db.commit()
    as_user(client, worker.user, worker.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    assert len(_push_events(db)) == 1
    assert mail == []


def test_sin_pa_el_reporte_se_guarda_igual(client, db, worker, mail):
    """#469 seccion E: sin PA activos el reporte se crea, no hay avisos y no se programa correo sin destinatarios."""
    as_user(client, worker.user, worker.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    assert _push_events(db) == []
    assert db.query(models.SupportReport).count() == 1
    assert mail == []


def test_fallo_de_la_cola_no_impide_crear_el_reporte(client, db, worker, mail, monkeypatch):
    """#469 seccion E: si la cola de push falla, el reporte se crea y responde 201."""
    make_user(db, role="admin")

    def _failing_enqueue(self, event_ids):
        raise RuntimeError("cola caida")

    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", _failing_enqueue)
    as_user(client, worker.user, worker.company)

    resp = client.post(ENDPOINT, json=_manual())

    assert resp.status_code == 201, resp.text
    assert db.query(models.SupportReport).count() == 1
