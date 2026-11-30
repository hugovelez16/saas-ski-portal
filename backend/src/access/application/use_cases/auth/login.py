"""Caso de uso: inicio de sesion con email y contrasena (OAuth2 password flow)."""

import secrets
from typing import Optional

from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.ports.auth_ports import DevAuthPort
from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import AuthenticationException

# Hash de relleno por clase de hasher: permite verificar siempre contra un hash
# (tiempo constante con usuario inexistente) sin contaminar hashers falsos de tests.
_dummy_hashes: dict[type, str] = {}


def _dummy_hash(hasher: PasswordHasherPort) -> str:
    key = type(hasher)
    if key not in _dummy_hashes:
        _dummy_hashes[key] = hasher.hash(secrets.token_urlsafe(32))
    return _dummy_hashes[key]


class LoginUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        hasher: PasswordHasherPort,
        dev_auth: DevAuthPort,
        issue_session: IssueAuthSessionUseCase,
    ):
        self.user_repo = user_repo
        self.hasher = hasher
        self.dev_auth = dev_auth
        self.issue_session = issue_session
        self._dummy_hash = _dummy_hash(hasher)

    async def execute(
        self,
        *,
        email: str,
        password: str,
        company_id: Optional[str] = None,
        device_name: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> AuthTokensResult:
        user = await self.user_repo.get_by_email(email)
        is_dev = self.dev_auth.is_dev_mode()
        dev_email = self.dev_auth.dev_admin_email()

        if is_dev and (user is None or email.strip().lower() == dev_email):
            user = self.dev_auth.ensure_dev_admin_user()
        else:
            password_hash = await self.user_repo.get_password_hash(user.id) if user else None
            # Verifica siempre contra un hash para que el tiempo no revele si el usuario existe.
            valid = self.hasher.verify(password, password_hash or self._dummy_hash)
            if not user or not password_hash or not valid:
                raise AuthenticationException("Incorrect username or password", www_authenticate="Bearer")

        return await self.issue_session.execute(
            user=user,
            company_id=company_id,
            device_name=device_name,
            ip_address=ip_address,
        )
