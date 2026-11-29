"""Caso de uso: inicio de sesion con email y contrasena (OAuth2 password flow)."""

from typing import Optional

from application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from application.use_cases.auth.models import AuthTokensResult
from domain.exceptions.domain_exceptions import AuthenticationException
from domain.ports.auth_ports import DevAuthPort
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.ports.security_ports import PasswordHasherPort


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
            if not user or not password_hash or not self.hasher.verify(password, password_hash):
                raise AuthenticationException("Incorrect username or password", www_authenticate="Bearer")

        return await self.issue_session.execute(
            user=user,
            company_id=company_id,
            device_name=device_name,
            ip_address=ip_address,
        )
