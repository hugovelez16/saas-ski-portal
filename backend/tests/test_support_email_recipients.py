"""`email_utils.send_support_report_email` con lista explicita de destinatarios (issue #469, seccion E).

No se conecta a ningun SMTP: `FastMail.send_message` se sustituye por un doble que captura el mensaje.
Con `recipients=None` el comportamiento de SUPPORT_EMAIL (issue #59) no cambia; ese caso lo cubre test_support_email.py.

Reglas: #469 seccion E (con lista, se envia a esa lista y no a SUPPORT_EMAIL, con el mismo contenido).
"""

import uuid
from datetime import UTC, datetime

import email_utils
import pytest
from src.support.domain.entities.support_report import SupportReport

PA_ONE = "pa.uno@test.com"
PA_TWO = "pa.dos@test.com"


@pytest.fixture
def sent(monkeypatch):
    """Captura los MessageSchema que llegarian a FastMail.send_message."""
    captured = []

    async def _fake_send_message(self, message, template_name=None):
        captured.append(message)

    monkeypatch.setattr(email_utils.FastMail, "send_message", _fake_send_message)
    return captured


def _report() -> SupportReport:
    return SupportReport(
        id=str(uuid.uuid4()),
        user_id=str(uuid.uuid4()),
        company_id=None,
        type="error",
        subject="No carga",
        description="Pantalla en blanco",
        url="/jornadas",
        technical_detail={"endpoint": "/v2/work-logs"},
        user_agent="test-agent",
        status="nuevo",
        created_at=datetime.now(UTC),
    )


@pytest.mark.asyncio
async def test_lista_explicita_envia_solo_a_esos_destinatarios(monkeypatch, sent):
    """#469 seccion E: con lista, el mensaje va a cada direccion de la lista, en su orden."""
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)

    await email_utils.send_support_report_email(_report(), "reporter@test.com", [PA_ONE, PA_TWO])

    assert len(sent) == 1
    assert [address.email for address in sent[0].recipients] == [PA_ONE, PA_TWO]


@pytest.mark.asyncio
async def test_lista_explicita_ignora_support_email(monkeypatch, sent):
    """#469 seccion E: si hay lista, SUPPORT_EMAIL no se anade como destinatario."""
    monkeypatch.setenv("SUPPORT_EMAIL", "soporte@test.com")

    await email_utils.send_support_report_email(_report(), "reporter@test.com", [PA_ONE])

    assert [address.email for address in sent[0].recipients] == [PA_ONE]


@pytest.mark.asyncio
async def test_lista_explicita_envia_aunque_support_email_no_este_definido(monkeypatch, sent):
    """#469 seccion E: una lista con destinatarios envia aunque SUPPORT_EMAIL no exista."""
    monkeypatch.delenv("SUPPORT_EMAIL", raising=False)

    await email_utils.send_support_report_email(_report(), "reporter@test.com", [PA_TWO])

    assert len(sent) == 1


@pytest.mark.asyncio
async def test_con_lista_el_contenido_es_el_mismo_que_con_support_email(monkeypatch, sent):
    """#469 seccion E: asunto, cuerpo HTML y texto plano no cambian respecto al envio a SUPPORT_EMAIL."""
    report = _report()
    monkeypatch.setenv("SUPPORT_EMAIL", "soporte@test.com")

    await email_utils.send_support_report_email(report, "reporter@test.com")
    await email_utils.send_support_report_email(report, "reporter@test.com", [PA_ONE])

    by_support_email, by_list = sent
    assert by_list.subject == by_support_email.subject
    assert by_list.body == by_support_email.body
    assert by_list.alternative_body == by_support_email.alternative_body
