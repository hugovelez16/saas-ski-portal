"""Pruebas de la URL de autorizacion del adaptador de Google (#202, #442: selector de cuentas).

Las credenciales se generan en ejecucion; ningun test llama a Google.
"""

import secrets
from urllib.parse import parse_qs, urlsplit

import pytest
from src.access.domain.ports.oauth_provider_port import OAuthProviderError
from src.access.infrastructure.google_oauth_provider import AuthlibGoogleOAuthProvider

GOOGLE_AUTHORIZE_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"


@pytest.fixture
def google_env(monkeypatch):
    """Fija la configuracion de Google con valores generados y devuelve el client id."""
    client_id = secrets.token_urlsafe(16)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_ID", client_id)
    monkeypatch.setenv("GOOGLE_OAUTH_CLIENT_SECRET", secrets.token_urlsafe(32))
    monkeypatch.setenv("GOOGLE_OAUTH_REDIRECT_URI", "https://app.example.com/callback")
    return client_id


def test_authorization_url_points_to_google_with_select_account(google_env):
    """#442: la URL apunta al endpoint de Google y pide el selector de cuentas (prompt=select_account)."""
    provider = AuthlibGoogleOAuthProvider()

    url = provider.authorization_url(state=secrets.token_urlsafe(16))

    parts = urlsplit(url)
    assert url.startswith(GOOGLE_AUTHORIZE_ENDPOINT)
    assert parse_qs(parts.query).get("prompt") == ["select_account"]


def test_authorization_url_carries_state_client_and_openid_scope(google_env):
    """#202: la URL conserva state, response_type=code, scope con openid y el client id configurado."""
    provider = AuthlibGoogleOAuthProvider()
    state = secrets.token_urlsafe(16)

    url = provider.authorization_url(state=state)

    query = parse_qs(urlsplit(url).query)
    assert query["state"] == [state]
    assert query["response_type"] == ["code"]
    assert "openid" in query["scope"][0].split()
    assert query["client_id"] == [google_env]


def test_authorization_url_without_configuration_raises(monkeypatch):
    """#202: sin configuracion de Google no se genera URL y se lanza OAuthProviderError."""
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GOOGLE_OAUTH_REDIRECT_URI", raising=False)
    provider = AuthlibGoogleOAuthProvider()

    with pytest.raises(OAuthProviderError):
        provider.authorization_url(state=secrets.token_urlsafe(16))
