"""Caso de uso: solicitar enlace por correo para crear la primera contrasena (#401)."""

import logging

from src.access.application.use_cases.auth.abuse_limits import enforce_email_limit
from src.access.application.use_cases.user.common import load_user
from src.access.domain.ports.rate_limiter_port import RateLimiterPort
from src.access.domain.ports.security_ports import UserMailerPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException, EmailDeliveryException

logger = logging.getLogger(__name__)


class RequestFirstPasswordSetupUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        mailer: UserMailerPort,
        rate_limiter: RateLimiterPort,
    ):
        self.user_repo = user_repo
        self.mailer = mailer
        self.rate_limiter = rate_limiter

    async def execute(self, *, user_id: str) -> None:
        user = await load_user(self.user_repo, user_id)
        if user.has_password:
            raise BadRequestException("Account already has a password")

        enforce_email_limit(self.rate_limiter, "password_setup", user.email.strip().lower())

        try:
            await self.mailer.send_password_setup(user.email)
        except Exception as exc:
            logger.warning("Error sending password setup email to user %s (%s)", user.id, type(exc).__name__)
            raise EmailDeliveryException("Failed to send email.") from None
