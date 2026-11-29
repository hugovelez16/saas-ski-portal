"""Invariantes del administrador de plataforma (R-ACC-30, R-ACC-31, R-ACC-32)."""

from domain.entities.user import User, UserRole
from domain.exceptions.domain_exceptions import ConflictException, UnauthorizedDomainActionException
from domain.ports.repositories.user_repository_port import UserRepositoryPort


async def ensure_platform_admin_invariants(
    user_repo: UserRepositoryPort,
    *,
    actor_id: str,
    target: User,
    new_role: str | None,
    new_is_active: bool | None,
) -> None:
    """El PA no puede desactivarse ni degradarse a si mismo, y la plataforma no puede quedarse sin PA activos.

    `new_role` y `new_is_active` a None significan "sin cambio". El recuento se pide con bloqueo, por lo que el
    llamador debe escribir y confirmar en la misma transaccion.
    """
    deactivates = new_is_active is False
    removes_admin_role = new_role is not None and new_role != UserRole.ADMIN.value

    if actor_id == target.id:
        if deactivates:
            raise UnauthorizedDomainActionException("No puedes desactivar tu propia cuenta")
        if removes_admin_role:
            raise UnauthorizedDomainActionException("No puedes cambiar tu propio rol de plataforma")
        return

    target_is_active_admin = target.role == UserRole.ADMIN and bool(target.is_active)
    if target_is_active_admin and (deactivates or removes_admin_role):
        if await user_repo.count_active_platform_admins(for_update=True) - 1 < 1:
            raise ConflictException("La plataforma no puede quedarse sin administradores")
