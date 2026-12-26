"""Aviso al PA por altas publicas y cableado del notificador en /v2/auth/register y /v2/admin (issue #469, seccion D).

Reglas: #469 seccion D (un registro publico confirmado con PA activo crea 1 aviso pa_user_registered sin empresa;
las altas manuales del PA y los registros con correo existente no crean ninguno).
El correo de verificacion se sustituye por un doble: el SMTP real nunca se usa.
"""

import secrets

import email_utils
import models
import pytest
from src.push.infrastructure import background_tasks_queue
from src.push.infrastructure.background_tasks_queue import BackgroundTasksQueue

from tests.factories import as_user, make_user

KIND = "pa_user_registered"
REAL_ENQUEUE = BackgroundTasksQueue.enqueue


@pytest.fixture(autouse=True)
def sin_despacho(monkeypatch):
    """El despacho real no forma parte de estas pruebas: el aviso debe quedar pendiente."""
    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", lambda self, event_ids: None)


@pytest.fixture
def verification_mail(monkeypatch):
    sent: list[dict] = []

    async def _fake_send(email: str, *, first_name: str = "", token: str):
        sent.append({"email": email})

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_send)
    return sent


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _register_body(email: str) -> dict:
    return {"email": email, "password": _pw(), "first_name": "Laura", "last_name": "Gomez"}


def _events(db) -> list[models.NotificationEvent]:
    return db.query(models.NotificationEvent).filter_by(kind=KIND).all()


def test_registro_publico_con_pa_activo_crea_un_aviso_sin_empresa(client, db, verification_mail):
    """#469 seccion D: POST de registro publico -> 1 NotificationEvent pa_user_registered, company_id NULL."""
    pa = make_user(db, role="admin")
    email = f"nuevo_{secrets.token_hex(4)}@vesotel.com"

    resp = client.post("/v2/auth/register", json=_register_body(email))

    assert resp.status_code == 202, resp.text
    events = _events(db)
    assert len(events) == 1
    assert events[0].company_id is None
    assert events[0].target_user_id == pa.id
    assert events[0].status == "pendiente"


def test_el_correo_de_verificacion_se_envia_antes_del_despacho_push(client, db, monkeypatch):
    """#469: las tareas corren en serie; el correo no espera a los reintentos del aviso al PA."""
    make_user(db, role="admin")
    order: list[str] = []

    async def _fake_mail(email: str, *, first_name: str = "", token: str):
        order.append("correo")

    async def _fake_dispatch(event_ids: list[str]):
        order.append("push")

    monkeypatch.setattr(email_utils, "send_email_verification_email", _fake_mail)
    monkeypatch.setattr(background_tasks_queue, "dispatch_notifications_job", _fake_dispatch)
    monkeypatch.setattr(BackgroundTasksQueue, "enqueue", REAL_ENQUEUE)
    email = f"nuevo_{secrets.token_hex(4)}@vesotel.com"

    resp = client.post("/v2/auth/register", json=_register_body(email))

    assert resp.status_code == 202, resp.text
    assert order == ["correo", "push"]


def test_pa_inactivo_no_recibe_aviso_de_registro_publico(client, db, verification_mail):
    """#469 seccion D: solo PA activos reciben el aviso; el alta se completa igual."""
    make_user(db, role="admin", is_active=False)
    email = f"nuevo_{secrets.token_hex(4)}@vesotel.com"

    resp = client.post("/v2/auth/register", json=_register_body(email))

    assert resp.status_code == 202, resp.text
    assert _events(db) == []
    assert db.query(models.User).filter_by(email=email).count() == 1


def test_correo_ya_registrado_no_crea_aviso(client, db, verification_mail):
    """#469 seccion D: un registro con correo existente no es un alta nueva y no notifica."""
    make_user(db, role="admin")
    existing = make_user(db, role="user")

    resp = client.post("/v2/auth/register", json=_register_body(existing.email))

    assert resp.status_code == 202, resp.text
    assert _events(db) == []


def test_alta_manual_de_usuario_del_pa_no_crea_aviso(client, db):
    """#469 seccion D: crear un usuario desde el panel del PA no genera aviso de registro publico."""
    pa = make_user(db, role="admin")
    as_user(client, pa)
    email = f"manual_{secrets.token_hex(4)}@vesotel.com"

    resp = client.post("/v2/admin/users", json={"email": email, "send_email": False})

    assert resp.status_code == 200, resp.text
    assert db.query(models.User).filter_by(email=email).count() == 1
    assert _events(db) == []


def test_alta_manual_de_empresa_del_pa_no_crea_aviso(client, db):
    """#469 seccion D: crear una empresa desde el panel del PA no genera aviso de registro publico."""
    pa = make_user(db, role="admin")
    as_user(client, pa)

    resp = client.post("/v2/admin/companies", json={"name": "Escuela Manual 469", "tax_config": {}})

    assert resp.status_code == 201, resp.text
    assert _events(db) == []
