"""Invariantes del administrador de plataforma (R-ACC-30, R-ACC-31, R-ACC-32)."""

from domain.entities.user import User, UserRole
from domain.exceptions.domain_exceptions import (
    ConflictException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
)
from domain.ports.repositories.user_repository_port import UserRepositoryPort


async def _reload_locked(user_repo: UserRepositoryPort, user_id: str) -> User:
    locked = await user_repo.get_by_id(user_id, for_update=True)
    if locked is None:
        raise EntityNotFoundException("User not found")
    return locked


async def ensure_platform_admin_invariants(
    user_repo: UserRepositoryPort,
    *,
    actor_id: str,
    target: User,
    new_role: str | None,
    new_is_active: bool | None,
) -> User:
    """El PA no puede desactivarse ni degradarse a si mismo, y la plataforma no puede quedarse sin PA activos.

    `new_role` y `new_is_active` a None significan "sin cambio". Relee y bloquea al objetivo con `for_update`
    en la misma transaccion (bloqueando antes los PA activos ordenados por id si aplica, para evitar deadlocks)
    y devuelve la entidad actualizada bajo bloqueo para que el llamador escriba sin lost updates.
    """
    deactivates = new_is_active is False
    removes_admin_role = new_role is not None and new_role != UserRole.ADMIN.value

    if actor_id == target.id:
        if deactivates:
            raise UnauthorizedDomainActionException("No puedes desactivar tu propia cuenta")
        if removes_admin_role:
            raise UnauthorizedDomainActionException("No puedes cambiar tu propio rol de plataforma")
        return await _reload_locked(user_repo, target.id)

    affects_pa = deactivates or removes_admin_role
    active_admins: int | None = None
    # Bloquear primero los PA activos ordenados por id evita deadlocks si dos PA se modifican mutuamente.
    if affects_pa and target.role == UserRole.ADMIN:
        active_admins = await user_repo.count_active_platform_admins(for_update=True)

    locked_target = await _reload_locked(user_repo, target.id)
    target_is_active_admin = locked_target.role == UserRole.ADMIN and bool(locked_target.is_active)
    if target_is_active_admin and affects_pa:
        if active_admins is None:
            active_admins = await user_repo.count_active_platform_admins(for_update=True)
        if active_admins - 1 < 1:
            raise ConflictException("La plataforma no puede quedarse sin administradores")

    return locked_target
