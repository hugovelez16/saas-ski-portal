"""Adaptador de Google OpenID Connect sobre authlib (#202). Unico punto que habla con Google."""

import logging
import os

from authlib.integrations.httpx_client import AsyncOAuth2Client

from src.access.domain.ports.oauth_provider_port import (
    GoogleIdentity,
    GoogleOAuthProviderPort,
    OAuthProviderError,
)

logger = logging.getLogger(__name__)

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
GOOGLE_SCOPE = "openid email profile"
# Fuerza el selector de cuentas de Google aunque haya una sesion abierta en el navegador (#442).
GOOGLE_PROMPT = "select_account"
HTTP_TIMEOUT_SECONDS = 10.0


class AuthlibGoogleOAuthProvider(GoogleOAuthProviderPort):
    def __init__(self) -> None:
        self._client_id = (os.getenv("GOOGLE_OAUTH_CLIENT_ID") or "").strip()
        self._client_secret = (os.getenv("GOOGLE_OAUTH_CLIENT_SECRET") or "").strip()
        self._redirect_uri = (os.getenv("GOOGLE_OAUTH_REDIRECT_URI") or "").strip()

    def is_configured(self) -> bool:
        return bool(self._client_id and self._client_secret and self._redirect_uri)

    def _client(self) -> AsyncOAuth2Client:
        return AsyncOAuth2Client(
            self._client_id,
            self._client_secret,
            redirect_uri=self._redirect_uri,
            scope=GOOGLE_SCOPE,
            timeout=HTTP_TIMEOUT_SECONDS,
        )

    def authorization_url(self, *, state: str) -> str:
        if not self.is_configured():
            raise OAuthProviderError("Google OAuth no configurado")
        client = self._client()
        url, _ = client.create_authorization_url(
            GOOGLE_AUTHORIZE_URL, state=state, prompt=GOOGLE_PROMPT
        )
        return url

    async def fetch_identity(self, *, code: str) -> GoogleIdentity:
        if not self.is_configured():
            raise OAuthProviderError("Google OAuth no configurado")
        try:
            async with self._client() as client:
                await client.fetch_token(GOOGLE_TOKEN_URL, code=code)
                response = await client.get(GOOGLE_USERINFO_URL)
                response.raise_for_status()
                data = response.json()
                return GoogleIdentity(
                    subject=str(data["sub"]),
                    email=str(data["email"]),
                    email_verified=_as_bool(data.get("email_verified")),
                    first_name=str(data.get("given_name") or ""),
                    last_name=str(data.get("family_name") or ""),
                )
        except Exception as exc:
            # Solo el tipo de error: el mensaje de authlib puede contener el codigo o parte de la respuesta.
            logger.warning("Fallo al obtener la identidad de Google (%s)", type(exc).__name__)
            raise OAuthProviderError("No se pudo obtener la identidad de Google") from exc


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    return isinstance(value, str) and value.strip().lower() == "true"
