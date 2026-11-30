"""Caso de uso: desactivar el 2FA de un usuario que perdio su autenticador."""

from audit import AuditAction

from src.access.application.use_cases.user.common import load_user
from src.access.domain.ports.security_ports import TwoFactorFailureStorePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import BadRequestException


class ResetUserTwoFactorUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        audit_log: AuditLogPort,
        failure_store: TwoFactorFailureStorePort,
    ):
        self.user_repo = user_repo
        self.audit_log = audit_log
        self.failure_store = failure_store

    async def execute(self, *, actor_id: str, user_id: str) -> None:
        """Audita antes de desactivar (misma transaccion) y limpia los intentos fallidos al final."""
        user = await load_user(self.user_repo, user_id)
        if not user.is_2fa_enabled and not user.has_otp_secret:
            raise BadRequestException("2FA not enabled for this user")

        await self.audit_log.record(
            action=AuditAction.TWO_FA_RESET,
            actor_id=actor_id,
            target_user_id=user.id,
            extra={"target_email": user.email},
        )
        await self.user_repo.disable_two_factor(user.id)
        self.failure_store.clear(user.id)
