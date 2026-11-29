"""Caso de uso: activar o desactivar un usuario como administrador de plataforma."""

from application.use_cases.user.common import audit_status_change, load_user
from domain.entities.user import User
from domain.ports.audit_port import AuditLogPort
from domain.ports.repositories.user_repository_port import UserRepositoryPort
from domain.services.platform_admin_invariants import ensure_platform_admin_invariants


class SetUserStatusUseCase:
    def __init__(self, user_repo: UserRepositoryPort, audit_log: AuditLogPort):
        self.user_repo = user_repo
        self.audit_log = audit_log

    async def execute(self, *, actor_id: str, user_id: str, is_active: bool) -> User:
        target = await load_user(self.user_repo, user_id)
        target = await ensure_platform_admin_invariants(
            self.user_repo, actor_id=actor_id, target=target, new_role=None, new_is_active=is_active
        )
        if bool(target.is_active) != is_active:
            await audit_status_change(self.audit_log, actor_id=actor_id, user=target, new_is_active=is_active)
        target.is_active = is_active
        return await self.user_repo.save(target)
