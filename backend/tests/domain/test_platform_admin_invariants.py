"""Invariantes del administrador de plataforma (R-ACC-30, R-ACC-31, R-ACC-32)."""

import pytest
from domain.entities.user import User, UserRole
from domain.exceptions.domain_exceptions import ConflictException, UnauthorizedDomainActionException
from domain.services.platform_admin_invariants import ensure_platform_admin_invariants


class _CountingRepo:
    """Doble minimo: solo expone el recuento de PA activos y registra como se pide."""

    def __init__(self, active_admins: int):
        self.active_admins = active_admins
        self.calls: list[bool] = []

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        self.calls.append(for_update)
        return self.active_admins


def _admin(user_id: str = "pa-1", *, is_active: bool = True) -> User:
    return User(id=user_id, email=f"{user_id}@test.com", role=UserRole.ADMIN, is_active=is_active)


def _regular(user_id: str = "u-1") -> User:
    return User(id=user_id, email=f"{user_id}@test.com", role=UserRole.USER)


async def test_self_deactivation_is_forbidden():
    """R-ACC-31: un PA no puede desactivarse a si mismo."""
    repo = _CountingRepo(active_admins=2)
    target = _admin()

    with pytest.raises(UnauthorizedDomainActionException) as exc:
        await ensure_platform_admin_invariants(
            repo, actor_id=target.id, target=target, new_role=None, new_is_active=False
        )

    assert "No puedes desactivar tu propia cuenta" in str(exc.value)


async def test_self_demotion_is_forbidden():
    """R-ACC-30: un usuario no puede cambiar su propio rol de plataforma."""
    repo = _CountingRepo(active_admins=2)
    target = _admin()

    with pytest.raises(UnauthorizedDomainActionException) as exc:
        await ensure_platform_admin_invariants(
            repo, actor_id=target.id, target=target, new_role="user", new_is_active=None
        )

    assert "No puedes cambiar tu propio rol de plataforma" in str(exc.value)


@pytest.mark.parametrize("change", [{"new_role": None, "new_is_active": False}, {"new_role": "user", "new_is_active": None}])
async def test_last_active_platform_admin_cannot_be_removed(change):
    """R-ACC-32: ningun cambio deja la plataforma sin PA activo (409)."""
    repo = _CountingRepo(active_admins=1)

    with pytest.raises(ConflictException) as exc:
        await ensure_platform_admin_invariants(repo, actor_id="other", target=_admin("pa-last"), **change)

    assert "La plataforma no puede quedarse sin administradores" in str(exc.value)


async def test_other_admin_can_be_deactivated_when_another_remains():
    """R-ACC-32: con al menos otro PA activo, desactivar a un PA distinto del actor es valido."""
    repo = _CountingRepo(active_admins=2)

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=_admin("pa-2"), new_role=None, new_is_active=False
    )


async def test_count_is_requested_with_for_update():
    """R-ACC-32: el recuento se pide con bloqueo (for_update=True) para serializar cambios concurrentes."""
    repo = _CountingRepo(active_admins=3)

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=_admin("pa-2"), new_role="user", new_is_active=None
    )

    assert repo.calls == [True]


async def test_non_admin_target_never_counts_admins():
    """R-ACC-32: modificar a un usuario que no es PA no consulta ni bloquea el recuento."""
    repo = _CountingRepo(active_admins=1)

    await ensure_platform_admin_invariants(
        repo, actor_id="pa-1", target=_regular(), new_role=None, new_is_active=False
    )

    assert repo.calls == []


async def test_inactive_admin_target_does_not_reduce_active_count():
    """R-ACC-32: un PA ya inactivo no cuenta como activo, asi que tocarlo no puede dejar la plataforma sin PA."""
    repo = _CountingRepo(active_admins=1)

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=_admin("pa-off", is_active=False), new_role="user", new_is_active=None
    )
