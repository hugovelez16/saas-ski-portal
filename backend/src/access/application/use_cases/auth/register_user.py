"""Caso de uso: alta publica con correo/contrasena, empresa autonoma y verificacion de email (#200)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Optional

from audit import AuditAction

from src.access.application.use_cases.auth.abuse_limits import check_registration_abuse
from src.access.application.use_cases.auth.models import VerificationEmailTask
from src.access.domain.entities.email_verification import EmailVerificationToken, generate_verification_token
from src.access.domain.entities.user import User
from src.access.domain.ports.auth_ports import EmailVerificationMailerPort
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort
from src.access.domain.ports.public_registration_notifier_port import PublicRegistrationNotifierPort
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.registration_abuse_signal_port import RegistrationAbuseSignalPort
from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.verification_failure_alert_port import VerificationFailureAlertPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import DEFAULT_MEMBER_SORT_ORDER
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.shared.domain.domain_exceptions import ConflictException

logger = logging.getLogger(__name__)

COMPANY_NAME_MAX = 120


def build_autonomous_company_name(first_name: str, last_name: str) -> str:
    """Construye el nombre 'Empresa de <Nombre> <Apellido>' limitado a 120 caracteres (R-ACC-75)."""
    display = " ".join(part.strip() for part in (first_name, last_name) if part and part.strip())
    name = f"Empresa de {display}".strip() if display else "Empresa propia"
    return name[:COMPANY_NAME_MAX].rstrip()


def default_public_worklog_definitions() -> dict[str, dict[str, Any]]:
    """Devuelve los tres tipos de turno iniciales sin pluses para el alta publica (R-ACC-76)."""
    return {
        "por_horas": {"unit": "hours", "label": "Por horas", "options": [], "is_active": True},
        "por_dias": {"unit": "days", "label": "Por dias", "options": [], "is_active": True},
        "fijo": {"unit": "fixed", "label": "Fijo", "options": [], "is_active": True},
    }


async def create_autonomous_account(
    *,
    user_repo: UserRepositoryPort,
    company_repo: CompanyRepositoryPort,
    member_repo: CompanyMemberRepositoryPort,
    audit_log: AuditLogPort,
    email: str,
    first_name: str,
    last_name: str,
    hashed_password: str,
    has_password: bool = True,
    verified: bool,
    source: str,
) -> Optional[tuple[User, Company]]:
    """Crea usuario, empresa autonoma (R-ACC-75), membresia worker y auditoria USER_REGISTERED sin confirmar.

    Todas las escrituras usan `commit=False`: el llamador confirma o revierte la transaccion. Devuelve None si el
    correo ya existe (ConflictException); en ese caso la sesion ya queda revertida por el repositorio.
    """
    try:
        user = await user_repo.add(
            email=email,
            first_name=first_name,
            last_name=last_name,
            hashed_password=hashed_password,
            must_change_password=False,
            has_password=has_password,
            verified=verified,
            commit=False,
        )
    except ConflictException:
        return None

    company = Company(
        id=str(uuid.uuid4()),
        name=build_autonomous_company_name(first_name, last_name),
        tax_config={},
        worklog_definitions=default_public_worklog_definitions(),
        settings={},
        platform_settings={},
        is_active=True,
        is_managed=False,
    )
    await company_repo.save(company, commit=False)

    member = CompanyMember(
        user_id=user.id,
        company_id=company.id,
        role=CompanyRole.WORKER,
        is_active=True,
        sort_order=DEFAULT_MEMBER_SORT_ORDER,
        is_gross=False,
        rates_config={},
        settings={},
    )
    await member_repo.save(member, commit=False)

    await audit_log.record(
        action=AuditAction.USER_REGISTERED,
        actor_id=user.id,
        company_id=company.id,
        target_user_id=user.id,
        new_value={
            "email": user.email,
            "company_name": company.name,
            "is_managed": False,
            "member_role": CompanyRole.WORKER.value,
        },
        extra={"source": source},
    )
    return user, company


async def notify_public_registration(notifier: PublicRegistrationNotifierPort | None) -> None:
    """Avisa al PA tras el commit de un alta nueva (#469). Un fallo se registra y no se propaga."""
    if notifier is None:
        return
    try:
        await notifier.notify()
    except Exception:
        logger.exception("No se pudo avisar al PA del alta publica")


class RegisterUserUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        company_repo: CompanyRepositoryPort,
        member_repo: CompanyMemberRepositoryPort,
        verification_repo: EmailVerificationRepositoryPort,
        hasher: PasswordHasherPort,
        mailer: EmailVerificationMailerPort,
        audit_log: AuditLogPort,
        rate_limiter: RateLimiterPort,
        registration_notifier: PublicRegistrationNotifierPort | None = None,
        abuse_signal: RegistrationAbuseSignalPort | None = None,
        verification_failure_alert: VerificationFailureAlertPort | None = None,
    ):
        self.user_repo = user_repo
        self.company_repo = company_repo
        self.member_repo = member_repo
        self.verification_repo = verification_repo
        self.hasher = hasher
        self.mailer = mailer
        self.audit_log = audit_log
        self.rate_limiter = rate_limiter
        self.registration_notifier = registration_notifier
        self.abuse_signal = abuse_signal
        self.verification_failure_alert = verification_failure_alert

    async def execute(
        self, *, email: str, password: str, first_name: str, last_name: str
    ) -> Optional[VerificationEmailTask]:
        """Registra usuario, empresa autonoma, membresia, token y auditoria en una sola transaccion atomica.

        Calcula siempre el hash de contrasena antes de consultar si el correo existe para igualar tiempos.
        El correo se envia despues del commit en segundo plano; si el envio falla no revierte el alta (R-ACC-84).
        """
        normalized_email = email.strip().lower()
        await check_registration_abuse(self.rate_limiter, "register", normalized_email, self.abuse_signal)
        clean_first = first_name.strip()
        clean_last = last_name.strip()
        hashed_password = self.hasher.hash(password)
        raw_token, token_hash = generate_verification_token()

        if await self.user_repo.get_by_email(normalized_email) is not None:
            return None

        try:
            created = await create_autonomous_account(
                user_repo=self.user_repo,
                company_repo=self.company_repo,
                member_repo=self.member_repo,
                audit_log=self.audit_log,
                email=normalized_email,
                first_name=clean_first,
                last_name=clean_last,
                hashed_password=hashed_password,
                verified=False,
                source="public_register",
            )
            if created is None:
                await self.verification_repo.rollback()
                return None
            user, _company = created

            now = datetime.now(UTC)
            token_entity = EmailVerificationToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=EmailVerificationToken.default_expires_at(now),
            )
            await self.verification_repo.create_token(token_entity, commit=False)
            await self.verification_repo.commit()
            task = VerificationEmailTask(
                user_id=user.id,
                email=user.email,
                first_name=user.first_name,
                token=raw_token,
            )
        except Exception:
            await self.verification_repo.rollback()
            raise
        await notify_public_registration(self.registration_notifier)
        return task

    async def send_verification_email(self, task: VerificationEmailTask) -> None:
        """Envia el enlace tras el commit; ante fallo solo registra el id de usuario sin correo ni token.

        El aviso al PA se llama fuera del bloque except para no encadenar la excepcion SMTP en sus logs.
        """
        failed = False
        try:
            await self.mailer.send_verification(
                email=task.email,
                first_name=task.first_name,
                token=task.token,
            )
        except Exception as exc:
            failed = True
            logger.error("Error enviando correo de verificacion para usuario %s (%s)", task.user_id, type(exc).__name__)
        if failed and self.verification_failure_alert is not None:
            try:
                await self.verification_failure_alert.notify()
            except Exception:
                logger.exception("No se pudo avisar al PA del fallo de correo de verificacion")
