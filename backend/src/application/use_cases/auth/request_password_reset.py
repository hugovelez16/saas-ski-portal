"""Caso de uso: solicitar restablecimiento de contrasena por correo (respuesta uniforme anti-enumeracion)."""

import logging

from domain.exceptions.domain_exceptions import EmailDeliveryException
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.ports.security_ports import UserMailerPort

logger = logging.getLogger(__name__)


class RequestPasswordResetUseCase:
    def __init__(self, user_repo: UserRepositoryPort, mailer: UserMailerPort):
        self.user_repo = user_repo
        self.mailer = mailer

    async def execute(self, *, email: str) -> None:
        user = await self.user_repo.get_by_email(email)
        if not user:
            return

        try:
            await self.mailer.send_password_reset(user.email)
        except Exception:
            logger.warning("Error sending password reset email to user %s", user.id)
            raise EmailDeliveryException("Failed to send password reset email.")
