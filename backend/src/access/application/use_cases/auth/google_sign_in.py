"""Caso de uso: acceso con Google (#202, #272, R-ACC-75, R-ACC-10). Entra, crea cuenta verificada o rechaza.

#272: la cuenta queda ligada al `sub` de Google en el primer acceso; un `sub` ligado a otra cuenta o una cuenta
ligada a otro `sub` se rechazan con `REASON_ACCOUNT_MISMATCH`.
"""

import secrets
from typing import Optional

from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.application.use_cases.auth.register_user import (
    create_autonomous_account,
    notify_public_registration,
)
from src.access.domain.entities.user import User
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort
from src.access.domain.ports.oauth_provider_port import GoogleIdentity
from src.access.domain.ports.public_registration_notifier_port import PublicRegistrationNotifierPort
from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.control_chars import strip_control_chars
from src.shared.domain.domain_exceptions import ConflictException, UnauthorizedDomainActionException

REASON_EMAIL_UNVERIFIED = "google_email_unverified"
REASON_ACCOUNT_UNVERIFIED = "account_unverified"
REASON_SUSPENDED = "suspended"
REASON_ACCOUNT_MISMATCH = "google_account_mismatch"
REASON_PROVIDER = "provider"


class GoogleSignInRejected(UnauthorizedDomainActionException):
    """Acceso con Google rechazado. `reason` es el codigo que la capa HTTP traslada a /login."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class GoogleSignInUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        audit_log: AuditLogPort,
        hasher: PasswordHasherPort,
        issue_session: IssueAuthSessionUseCase,
        verification_repo: EmailVerificationRepositoryPort,
        registration_notifier: PublicRegistrationNotifierPort | None = None,
    ):
        self.user_repo = user_repo
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.audit_log = audit_log
        self.hasher = hasher
        self.issue_session = issue_session
        # Mismo mecanismo de transaccion que RegisterUserUseCase: commit y rollback de la sesion compartida.
        self.verification_repo = verification_repo
        self.registration_notifier = registration_notifier

    async def execute(
        self,
        *,
        identity: GoogleIdentity,
        device_name: Optional[str],
        ip_address: Optional[str],
    ) -> AuthTokensResult:
        if not identity.email_verified:
            raise GoogleSignInRejected(REASON_EMAIL_UNVERIFIED)

        email = identity.email.strip().lower()
        subject = identity.subject.strip()
        if not subject:
            # Sin `sub` no se puede ligar la cuenta: se trata como respuesta invalida del proveedor.
            raise GoogleSignInRejected(REASON_PROVIDER)
        linked = await self.user_repo.get_by_google_sub(subject)
        if linked is not None and linked.email.strip().lower() != email:
            raise GoogleSignInRejected(REASON_ACCOUNT_MISMATCH)

        user = await self.user_repo.get_by_email(email)
        if user is None:
            user = await self._create_verified_account(identity, email, subject)
        if user is None:
            # Carrera: otra peticion creo la cuenta entre la consulta y el alta; se sigue por la rama de existente.
            user = await self.user_repo.get_by_email(email)
        if user is None:
            raise ConflictException("No se pudo resolver la cuenta de Google")
        if user.google_sub is not None and user.google_sub != subject:
            raise GoogleSignInRejected(REASON_ACCOUNT_MISMATCH)

        if not user.is_active:
            raise GoogleSignInRejected(REASON_SUSPENDED)
        if user.email_verified_at is None:
            raise GoogleSignInRejected(REASON_ACCOUNT_UNVERIFIED)
        if user.google_sub is None:
            if not await self.user_repo.link_google_sub(user.id, subject):
                raise GoogleSignInRejected(REASON_ACCOUNT_MISMATCH)

        return await self.issue_session.execute(
            user=user,
            device_name=device_name,
            ip_address=ip_address,
        )

    async def _create_verified_account(self, identity: GoogleIdentity, email: str, subject: str) -> Optional[User]:
        """Alta con correo ya verificado por Google. La contrasena generada no es conocida: se fija con 'olvide mi contrasena'."""
        try:
            created = await create_autonomous_account(
                user_repo=self.user_repo,
                company_repo=self.company_repo,
                member_repo=self.member_repo,
                audit_log=self.audit_log,
                email=email,
                first_name=strip_control_chars(identity.first_name).strip(),
                last_name=strip_control_chars(identity.last_name).strip(),
                hashed_password=self.hasher.hash(secrets.token_urlsafe(32)),
                has_password=False,
                verified=True,
                source="google",
            )
            if created is None:
                await self.verification_repo.rollback()
                return None
            # Liga el sub en la misma transaccion del alta; si el sub ya pertenece a otra cuenta, se revierte todo.
            if not await self.user_repo.link_google_sub(created[0].id, subject, commit=False):
                raise GoogleSignInRejected(REASON_ACCOUNT_MISMATCH)
            await self.verification_repo.commit()
        except Exception:
            await self.verification_repo.rollback()
            raise
        await notify_public_registration(self.registration_notifier)
        user = created[0]
        user.google_sub = subject
        return user
