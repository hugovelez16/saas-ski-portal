"""Caso de uso: actualizar un usuario como administrador de plataforma."""

import logging

from application.use_cases.user.common import audit_status_change, load_user
from domain.entities.user import User, UserRole
from domain.exceptions.domain_exceptions import ConflictException
from domain.ports.audit_port import AuditLogPort
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.services.platform_admin_invariants import ensure_platform_admin_invariants

logger = logging.getLogger(__name__)


class UpdateUserUseCase:
    def __init__(self, user_repo: UserRepositoryPort, audit_log: AuditLogPort):
        self.user_repo = user_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: str, user_id: str, changes: dict) -> User:
        """`changes` solo lleva los campos enviados. role, is_active y email a None se ignoran (como v1)."""
        target = await load_user(self.user_repo, user_id)
        new_email = changes.get("email")
        if new_email is not None and new_email.strip().lower() != target.email.strip().lower():
            if await self.user_repo.get_by_email(new_email):
                raise ConflictException("Email already registered")
        new_role = changes.get("role")
        new_is_active = changes.get("is_active")
        await ensure_platform_admin_invariants(
            self.user_repo, actor_id=actor_id, target=target, new_role=new_role, new_is_active=new_is_active
        )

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
                try:
                    target.role = UserRole(str(getattr(value, "value", value)))
                except ValueError:
                    logger.warning("Invalid role value for user update")
            elif key in ("first_name", "last_name", "email", "is_active"):
                setattr(target, key, value)
