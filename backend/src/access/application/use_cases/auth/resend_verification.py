"""Caso de uso: reenvio uniforme de enlace de verificacion de correo (#200)."""

import logging
import uuid
from datetime import UTC, datetime
from typing import Optional

from src.access.application.use_cases.auth.abuse_limits import check_registration_abuse
from src.access.application.use_cases.auth.models import VerificationEmailTask
from src.access.domain.entities.email_verification import EmailVerificationToken, generate_verification_token
from src.access.domain.ports.auth_ports import EmailVerificationMailerPort
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.registration_abuse_signal_port import RegistrationAbuseSignalPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.verification_failure_alert_port import VerificationFailureAlertPort

logger = logging.getLogger(__name__)


class ResendVerificationUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        verification_repo: EmailVerificationRepositoryPort,
        mailer: EmailVerificationMailerPort,
        rate_limiter: RateLimiterPort,
        abuse_signal: RegistrationAbuseSignalPort | None = None,
        verification_failure_alert: VerificationFailureAlertPort | None = None,
    ):
        self.user_repo = user_repo
        self.verification_repo = verification_repo
        self.mailer = mailer
        self.rate_limiter = rate_limiter
        self.abuse_signal = abuse_signal
        self.verification_failure_alert = verification_failure_alert

    async def execute(self, *, email: str) -> Optional[VerificationEmailTask]:
        """Invalida tokens previos y crea uno nuevo en BD; iguala el trabajo si no procede enviar."""
        normalized_email = email.strip().lower()
        await check_registration_abuse(self.rate_limiter, "resend", normalized_email, self.abuse_signal)
        now = datetime.now(UTC)
        raw_token, token_hash = generate_verification_token()
        user = await self.user_repo.get_by_email(normalized_email)

        try:
            if user is None or user.is_active is False or user.email_verified_at is not None:
                # Trabajo equivalente sin efectos secundarios para no filtrar estado por tiempos (R-ACC-86).
                await self.verification_repo.invalidate_active_for_user(str(uuid.uuid4()), used_at=now, commit=False)
                await self.verification_repo.get_by_token_hash(token_hash)
                await self.verification_repo.commit()
                return None

            await self.verification_repo.invalidate_active_for_user(user.id, used_at=now, commit=False)
            token_entity = EmailVerificationToken(
                user_id=user.id,
                token_hash=token_hash,
                expires_at=EmailVerificationToken.default_expires_at(now),
            )
            await self.verification_repo.create_token(token_entity, commit=False)
            await self.verification_repo.commit()
            return VerificationEmailTask(
                user_id=user.id,
                email=user.email,
                first_name=user.first_name,
                token=raw_token,
            )
        except Exception:
            await self.verification_repo.rollback()
            raise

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
            logger.error("Error reenviando correo de verificacion para usuario %s (%s)", task.user_id, type(exc).__name__)
        if failed and self.verification_failure_alert is not None:
            try:
                await self.verification_failure_alert.notify()
            except Exception:
                logger.exception("No se pudo avisar al PA del fallo de correo de verificacion")
