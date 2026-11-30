"""Invariantes del administrador de plataforma (R-ACC-30, R-ACC-31, R-ACC-32)."""

from src.access.domain.entities.user import User, UserRole
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import (
    ConflictException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
)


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

    `new_role` y `new_is_active` a None significan "sin cambio". Si el cambio afecta a un PA (desactivar o quitar
    el rol de PA), el orden de bloqueo es siempre: primero el recuento bloqueado de PA activos y despues la fila
    del objetivo (`for_update`). Asi se evitan deadlocks entre dos PA que se modifican mutuamente y se incluyen los
    PA activados por otra transaccion. El rol real del objetivo solo se conoce bajo bloqueo, por eso el recuento se
    pide aunque el objetivo resulte no ser PA. Devuelve la entidad bloqueada para que el llamador escriba sin
    lost updates. Si el primer recuento deja la plataforma sin PA y el objetivo es PA activo, se repite el recuento
    con el objetivo ya bloqueado, porque otra transaccion pudo activarlo entre el recuento y ese bloqueo.
    En la rama del segundo recuento el orden de bloqueo deja de ser estrictamente monotono; si coincide con la
    activacion concurrente de otro PA, PostgreSQL puede abortar una transaccion con deadlock (40P01), que es
    aceptable porque no rompe la invariante.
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
    # Siempre el recuento de PA activos antes que la fila del objetivo (ver docstring).
    active_admins = 0
    if affects_pa:
        active_admins = await user_repo.count_active_platform_admins(for_update=True)

    locked_target = await _reload_locked(user_repo, target.id)
    target_is_active_admin = locked_target.role == UserRole.ADMIN and bool(locked_target.is_active)
    if target_is_active_admin and affects_pa:
        if active_admins - 1 < 1:
            # Otra transaccion pudo activar al objetivo como PA entre el recuento y el bloqueo de su fila; el primer
            # recuento no lo incluye, el segundo (con el objetivo ya bloqueado) si.
            active_admins = await user_repo.count_active_platform_admins(for_update=True)
            if active_admins - 1 < 1:
                raise ConflictException("La plataforma no puede quedarse sin administradores")

    return locked_target
