"""Pruebas del emisor `WebPushSender` con pywebpush simulado (issue #96): nunca hay red."""

import secrets
from datetime import UTC, datetime

import pytest
from src.push.domain.entities.push_subscription import PushSubscription
from src.push.domain.ports.push_sender_port import PushSendError
from src.push.infrastructure import webpush_sender


def _sub(endpoint: str) -> PushSubscription:
    return PushSubscription(
        id=secrets.token_hex(8),
        user_id=secrets.token_hex(8),
        endpoint=endpoint,
        p256dh=secrets.token_urlsafe(65),
        auth=secrets.token_urlsafe(16),
        user_agent=None,
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def fake_webpush(monkeypatch):
    calls: list = []
    monkeypatch.setattr(webpush_sender, "webpush", lambda **kwargs: calls.append(kwargs))
    return calls


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://evil.com\\@fcm.googleapis.com/x",
        "https://evil.example.com/x",
        "http://fcm.googleapis.com/x",
        "https://fcm.googleapis.com:8443/x",
    ],
)
def test_endpoint_invalido_no_llama_a_webpush(fake_webpush, endpoint):
    """Issue #96: un endpoint que no pasa la validacion lanza PushSendError y no se llama a webpush."""
    with pytest.raises(PushSendError):
        webpush_sender.WebPushSender._send_sync(_sub(endpoint), {"title": "t"}, "clave", "mailto:a@b.c")

    assert fake_webpush == []


def test_endpoint_valido_llama_a_webpush(fake_webpush):
    """Issue #96: un endpoint valido llega a webpush una sola vez."""
    endpoint = f"https://fcm.googleapis.com/fcm/send/{secrets.token_urlsafe(8)}"

    webpush_sender.WebPushSender._send_sync(_sub(endpoint), {"title": "t"}, "clave", "mailto:a@b.c")

    assert len(fake_webpush) == 1
    assert fake_webpush[0]["subscription_info"]["endpoint"] == endpoint
