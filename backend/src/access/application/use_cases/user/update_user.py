"""Caso de uso: actualizar un usuario como administrador de plataforma."""

from src.access.application.use_cases.user.common import audit_status_change, load_user
from src.access.domain.entities.user import User, UserRole
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.services.platform_admin_invariants import ensure_platform_admin_invariants
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import ConflictException, ValidationDomainException

ASSIGNABLE_ROLES = (UserRole.USER.value,)
MSG_PLATFORM_ADMIN_ENDPOINT_FORBIDDEN = (
    "El rol de administrador de plataforma solo se concede por seed o comando de servidor"
)


class UpdateUserUseCase:
    def __init__(self, user_repo: UserRepositoryPort, audit_log: AuditLogPort):
        self.user_repo = user_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: str, user_id: str, changes: dict) -> User:
        """`changes` solo lleva los campos enviados. role, is_active y email a None se ignoran (como v1)."""
        try:
            return await self._execute(actor_id=actor_id, user_id=user_id, changes=changes)
        finally:
            # Sin commit, el bloqueo duraria hasta cerrar la sesion y otra peticion detendria el event loop.
            await self.user_repo.release_locks()

    async def _execute(self, *, actor_id: str, user_id: str, changes: dict) -> User:
        raw_role = changes.get("role")
        new_role = str(getattr(raw_role, "value", raw_role)) if raw_role is not None else None
        if new_role is not None and new_role not in ASSIGNABLE_ROLES:
            raise ValidationDomainException(MSG_PLATFORM_ADMIN_ENDPOINT_FORBIDDEN)

        target = await load_user(self.user_repo, user_id)
        new_is_active = changes.get("is_active")
        target = await ensure_platform_admin_invariants(
            self.user_repo, actor_id=actor_id, target=target, new_role=new_role, new_is_active=new_is_active
        )

        new_email = changes.get("email")
        if new_email is not None and new_email.strip().lower() != target.email.strip().lower():
            if await self.user_repo.get_by_email(new_email):
                raise ConflictException("Email already registered")

        if new_is_active is not None and bool(target.is_active) != new_is_active:
            await audit_status_change(self.audit_log, actor_id=actor_id, user=target, new_is_active=new_is_active)

        self._apply(target, changes)
        return await self.user_repo.save(target)

    @staticmethod
    def _apply(target: User, changes: dict) -> None:
        for key, value in changes.items():
            if value is None and key in ("role", "is_active", "email"):
                continue
            if key == "role":
                target.role = UserRole(str(getattr(value, "value", value)))
            elif key in ("first_name", "last_name", "email", "is_active"):
                setattr(target, key, value)
