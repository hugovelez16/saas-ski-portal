"""Caso de uso: verificacion de correo con token de un solo uso (24 h) (#200)."""

from datetime import UTC, datetime
from typing import NoReturn

from audit import AuditAction

from src.access.domain.entities.email_verification import hash_verification_token
from src.access.domain.ports.email_verification_repository_port import EmailVerificationRepositoryPort
from src.access.domain.ports.registration_abuse_signal_port import RegistrationAbuseSignalPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import BadRequestException

MSG_INVALID_VERIFICATION_TOKEN = "Enlace de verificacion invalido o caducado"


class VerifyEmailUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        verification_repo: EmailVerificationRepositoryPort,
        audit_log: AuditLogPort,
        abuse_signal: RegistrationAbuseSignalPort | None = None,
    ):
        self.user_repo = user_repo
        self.verification_repo = verification_repo
        self.audit_log = audit_log
        self.abuse_signal = abuse_signal

    async def _reject(self) -> NoReturn:
        """Rechazo generico (400, R-ACC-85): libera el bloqueo FOR UPDATE, avisa al PA si hay abuso y lanza."""
        await self.verification_repo.rollback()
        if self.abuse_signal is not None:
            await self.abuse_signal.verification_failed()
        raise BadRequestException(MSG_INVALID_VERIFICATION_TOKEN)

    async def execute(self, *, token: str) -> None:
        """Valida el token de verificacion, marca el correo verificado y audita el evento."""
        now = datetime.now(UTC)
        record = await self.verification_repo.get_by_token_hash(
            hash_verification_token(token),
            for_update=True,
        )
        if record is None or record.is_used() or record.is_expired(now):
            await self._reject()

        user = await self.user_repo.get_by_id(record.user_id, for_update=True)
        if user is None:
            await self._reject()

        await self.verification_repo.invalidate_active_for_user(user.id, used_at=now, commit=False)
        if user.email_verified_at is None:
            await self.user_repo.mark_email_verified(user.id, now, commit=False)
            await self.audit_log.record(
                action=AuditAction.USER_EMAIL_VERIFIED,
                actor_id=user.id,
                target_user_id=user.id,
                new_value={"email_verified_at": now.isoformat()},
                extra={"verification_id": record.id},
            )
        await self.verification_repo.commit()
