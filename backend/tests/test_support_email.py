"""Correo de reportes de soporte: `email_utils.send_support_report_email` (issue #59).

No se conecta a ningun SMTP: `FastMail.send_message` se sustituye por un doble que captura el mensaje.
El contenido del reporte (subject, description, technical_detail) procede del usuario y debe salir escapado.
"""

import uuid
from datetime import UTC, datetime

import email_utils
import pytest
from src.support.domain.entities.support_report import SupportReport

SUPPORT_RECIPIENT = "soporte@test.com"
PAYLOAD = "<script>alert(1)</script>"


@pytest.fixture
def sent(monkeypatch):
    """Captura los MessageSchema que llegarian a FastMail.send_message."""
    captured = []

    async def _fake_send_message(self, message, template_name=None):
        captured.append(message)

    monkeypatch.setattr(email_utils.FastMail, "send_message", _fake_send_message)
    return captured


def _report(**overrides) -> SupportReport:
    data = {
        "id": str(uuid.uuid4()),
        "user_id": str(uuid.uuid4()),
        "company_id": None,
        "type": "error",
        "subject": PAYLOAD,
        "description": PAYLOAD,
        "url": "/jornadas",
        "technical_detail": {"endpoint": PAYLOAD, "message": PAYLOAD},
        "user_agent": "test-agent",
        "status": "nuevo",
        "created_at": datetime.now(UTC),
    }
    data.update(overrides)
    return SupportReport(**data)


@pytest.mark.asyncio
async def test_contenido_del_usuario_sale_escapado_en_el_html(monkeypatch, sent):
    """Issue #59: subject, description y technical_detail se escapan; no aparece <script> literal."""
    monkeypatch.setenv("SUPPORT_EMAIL", SUPPORT_RECIPIENT)

    await email_utils.send_support_report_email(_report(), "reporter@test.com")

    assert len(sent) == 1
    html_body = sent[0].body
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_body
    assert "<script" not in html_body.lower()


@pytest.mark.asyncio
async def test_el_mensaje_incluye_texto_plano(monkeypatch, sent):
    """Issue #59: el correo lleva version de texto plano ademas del HTML."""
    monkeypatch.setenv("SUPPORT_EMAIL", SUPPORT_RECIPIENT)

    await email_utils.send_support_report_email(_report(), "reporter@test.com")

    assert len(sent) == 1
    message = sent[0]
    assert isinstance(message.alternative_body, str)
    assert message.alternative_body.strip()


@pytest.mark.asyncio
async def test_destinatario_es_support_email_leido_al_enviar(monkeypatch, sent):
    """Issue #59: el destinatario sale de SUPPORT_EMAIL en el momento del envio."""
    monkeypatch.setenv("SUPPORT_EMAIL", SUPPORT_RECIPIENT)

    await email_utils.send_support_report_email(_report(), "reporter@test.com")

    assert [address.email for address in sent[0].recipients] == [SUPPORT_RECIPIENT]


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [None, ""], ids=["sin-variable", "vacia"])
async def test_sin_support_email_no_envia_ni_falla(monkeypatch, sent, value):
    """Issue #59: sin SUPPORT_EMAIL (o vacia) no se llama a send_message y no se lanza error."""
    if value is None:
        monkeypatch.delenv("SUPPORT_EMAIL", raising=False)
    else:
        monkeypatch.setenv("SUPPORT_EMAIL", value)

    await email_utils.send_support_report_email(_report(), "reporter@test.com")

    assert sent == []
