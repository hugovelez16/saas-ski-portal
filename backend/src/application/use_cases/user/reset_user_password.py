"""Caso de uso: forzar el cambio de clave de un usuario y enviarle el enlace de restablecimiento."""

import logging

from application.use_cases.user.common import load_user
from domain.exceptions.domain_exceptions import EmailDeliveryException
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.ports.security_ports import UserMailerPort

logger = logging.getLogger(__name__)


class ResetUserPasswordUseCase:
    def __init__(self, user_repo: UserRepositoryPort, mailer: UserMailerPort):
        self.user_repo = user_repo
        self.mailer = mailer

    async def execute(self, *, user_id: str) -> None:
        user = await load_user(self.user_repo, user_id)
        user.must_change_password = True
        await self.user_repo.save(user)

        try:
            await self.mailer.send_password_reset(user.email)
        except Exception:
            logger.warning("Error sending password reset email to user %s", user.id)
            raise EmailDeliveryException("Failed to send email.")
