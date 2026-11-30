"""Utilidades compartidas por los casos de uso de usuarios."""

from audit import AuditAction

from src.access.domain.entities.user import User
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.domain.domain_exceptions import EntityNotFoundException

MSG_USER_NOT_FOUND = "User not found"


async def load_user(user_repo: UserRepositoryPort, user_id: str) -> User:
    user = await user_repo.get_by_id(user_id)
    if user is None:
        raise EntityNotFoundException(MSG_USER_NOT_FOUND)
    return user


async def audit_status_change(audit_log: AuditLogPort, *, actor_id: str, user: User, new_is_active: bool) -> None:
    """Registra el cambio de is_active; debe llamarse antes de guardar (misma transaccion)."""
    await audit_log.record(
        action=AuditAction.USER_STATUS_CHANGED,
        actor_id=actor_id,
        target_user_id=user.id,
        old_value={"is_active": bool(user.is_active)},
        new_value={"is_active": new_is_active},
    )
