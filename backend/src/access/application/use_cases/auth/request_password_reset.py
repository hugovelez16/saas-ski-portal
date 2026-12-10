"""Caso de uso: solicitar restablecimiento de contrasena por correo.

La respuesta HTTP es uniforme (anti-enumeracion): execute no envia nada y solo indica
si hay que enviar correo. El envio se hace en segundo plano con send_password_reset_email.
"""

import logging
from typing import Optional

from src.access.application.use_cases.auth.models import PasswordResetEmailTask
from src.access.domain.ports.security_ports import UserMailerPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort

logger = logging.getLogger(__name__)


class RequestPasswordResetUseCase:
    def __init__(self, user_repo: UserRepositoryPort, mailer: UserMailerPort):
        self.user_repo = user_repo
        self.mailer = mailer

    async def execute(self, *, email: str) -> Optional[PasswordResetEmailTask]:
        user = await self.user_repo.get_by_email(email)
        if not user:
            return None
        return PasswordResetEmailTask(user_id=user.id, email=user.email)

    async def send_password_reset_email(self, task: PasswordResetEmailTask) -> None:
        """Envia el enlace en segundo plano; ante fallo solo registra el id de usuario sin correo ni token."""
        try:
            await self.mailer.send_password_reset(task.email)
        except Exception as exc:
            logger.error("Error sending password reset email for user %s (%s)", task.user_id, type(exc).__name__)
