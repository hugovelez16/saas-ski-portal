"""Invariantes del administrador de plataforma (R-ACC-30, R-ACC-31, R-ACC-32)."""

import pytest
from src.access.domain.entities.user import User, UserRole
from src.access.domain.services.platform_admin_invariants import ensure_platform_admin_invariants
from src.shared.domain.domain_exceptions import (
    ConflictException,
    EntityNotFoundException,
    UnauthorizedDomainActionException,
)

_UNSET = object()


class _CountingRepo:
    """Doble minimo: expone get_by_id y el recuento de PA activos y registra como se piden."""

    def __init__(
        self,
        active_admins: int,
        locked_target: object = _UNSET,
        counts: list[int] | None = None,
    ):
        self.active_admins = active_admins
        # Secuencia de recuentos: cada llamada devuelve el siguiente y se repite el ultimo. Sin ella, siempre active_admins.
        self.counts = counts
        self.locked_target = locked_target
        self.calls: list[bool] = []
        self.get_by_id_calls: list[tuple[str, bool]] = []
        self.events: list[tuple[str, bool]] = []
        self._fallback_targets: dict[str, User] = {}

    async def get_by_id(self, user_id: str, *, for_update: bool = False) -> User | None:
        self.get_by_id_calls.append((user_id, for_update))
        self.events.append(("get_by_id", for_update))
        if self.locked_target is not _UNSET:
            return self.locked_target  # type: ignore[return-value]
        return self._fallback_targets.get(user_id) or _admin(user_id)

    async def count_active_platform_admins(self, *, for_update: bool = False) -> int:
        self.calls.append(for_update)
        self.events.append(("count", for_update))
        if self.counts is None:
            return self.active_admins
        index = min(len(self.calls) - 1, len(self.counts) - 1)
        return self.counts[index]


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


async def test_non_admin_target_locks_count_first_but_never_conflicts():
    """R-ACC-32 (#227): desactivar a un no PA bloquea antes el recuento (el rol real solo se sabe bajo bloqueo),
    pero no falla aunque solo quede un PA activo."""
    target = _regular()
    repo = _CountingRepo(active_admins=1, locked_target=target)

    await ensure_platform_admin_invariants(
        repo, actor_id="pa-1", target=target, new_role=None, new_is_active=False
    )

    assert repo.events == [("count", True), ("get_by_id", True)]


async def test_recount_under_target_lock_allows_deactivating_admin_when_another_became_active():
    """R-ACC-32 (#237): si el recuento previo al bloqueo del objetivo da 1 pero, ya con el objetivo bloqueado,
    hay 2 PA activos, la desactivacion es valida. Orden: count, get_by_id, count."""
    target = _admin("pa-2", is_active=True)
    repo = _CountingRepo(active_admins=1, locked_target=target, counts=[1, 2])

    result = await ensure_platform_admin_invariants(
        repo, actor_id="pa-1", target=target, new_role=None, new_is_active=False
    )

    assert result is target
    assert repo.events == [("count", True), ("get_by_id", True), ("count", True)]


async def test_recount_under_target_lock_still_blocks_when_only_target_remains():
    """R-ACC-32 (#237): si tras el segundo recuento sigue sin quedar otro PA activo, se rechaza con 409."""
    target = _admin("pa-2", is_active=True)
    repo = _CountingRepo(active_admins=1, locked_target=target, counts=[1, 1])

    with pytest.raises(ConflictException, match="La plataforma no puede quedarse sin administradores"):
        await ensure_platform_admin_invariants(
            repo, actor_id="pa-1", target=target, new_role=None, new_is_active=False
        )

    assert repo.events == [("count", True), ("get_by_id", True), ("count", True)]


async def test_inactive_admin_target_does_not_reduce_active_count():
    """R-ACC-32: un PA ya inactivo no cuenta como activo, asi que tocarlo no puede dejar la plataforma sin PA."""
    target = _admin("pa-off", is_active=False)
    repo = _CountingRepo(active_admins=1, locked_target=target)

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=target, new_role="user", new_is_active=None
    )


async def test_reloads_target_with_for_update_and_returns_locked_entity():
    """#215: relee al usuario objetivo con for_update=True y devuelve la entidad bloqueada."""
    stale = _admin("pa-2", is_active=True)
    locked = User(id="pa-2", email="pa-2@test.com", first_name="Nuevo", role=UserRole.ADMIN, is_active=True)
    repo = _CountingRepo(active_admins=2, locked_target=locked)

    result = await ensure_platform_admin_invariants(
        repo, actor_id="other", target=stale, new_role="user", new_is_active=None
    )

    assert result is locked
    assert repo.get_by_id_calls == [("pa-2", True)]


async def test_locks_active_admins_before_target_to_avoid_deadlock():
    """#215: bloquea primero los PA activos (ORDER BY id) y luego al objetivo para evitar deadlocks."""
    target = _admin("pa-2", is_active=True)
    repo = _CountingRepo(active_admins=2, locked_target=target)

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=target, new_role=None, new_is_active=False
    )

    assert repo.events == [("count", True), ("get_by_id", True)]


async def test_evaluates_invariant_against_locked_target_state():
    """#215: la invariante usa el estado leido bajo bloqueo, no el snapshot previo."""
    stale_inactive = _admin("pa-2", is_active=False)
    locked_active = _admin("pa-2", is_active=True)
    repo_became_active = _CountingRepo(active_admins=1, locked_target=locked_active)

    with pytest.raises(ConflictException, match="La plataforma no puede quedarse sin administradores"):
        await ensure_platform_admin_invariants(
            repo_became_active, actor_id="other", target=stale_inactive, new_role="user", new_is_active=None
        )

    stale_active = _admin("pa-2", is_active=True)
    locked_inactive = _admin("pa-2", is_active=False)
    repo_became_inactive = _CountingRepo(active_admins=1, locked_target=locked_inactive)

    result = await ensure_platform_admin_invariants(
        repo_became_inactive, actor_id="other", target=stale_active, new_role="user", new_is_active=None
    )

    assert result is locked_inactive


async def test_missing_target_on_locked_reload_raises_not_found():
    """#215: si la fila desaparece al releer bajo bloqueo, lanza EntityNotFoundException."""
    repo = _CountingRepo(active_admins=2, locked_target=None)

    with pytest.raises(EntityNotFoundException, match="User not found"):
        await ensure_platform_admin_invariants(
            repo, actor_id="other", target=_admin("pa-2"), new_role=None, new_is_active=False
        )


async def test_active_count_is_locked_before_target_when_snapshot_is_regular_and_deactivating():
    """#215, R-ACC-32: desactivar desde otro actor pide el recuento bloqueado antes de releer al objetivo,
    aunque el snapshot diga que no es PA (el estado real solo se conoce bajo bloqueo)."""
    repo = _CountingRepo(active_admins=2, locked_target=_admin("pa-2"))

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=_regular("pa-2"), new_role=None, new_is_active=False
    )

    assert repo.events == [("count", True), ("get_by_id", True)]


async def test_active_count_is_locked_before_target_when_snapshot_is_regular_and_demoting():
    """#215, R-ACC-32: quitar el rol admin desde otro actor pide el recuento bloqueado antes de releer al objetivo,
    aunque el snapshot diga que no es PA."""
    repo = _CountingRepo(active_admins=2, locked_target=_admin("pa-2"))

    await ensure_platform_admin_invariants(
        repo, actor_id="other", target=_regular("pa-2"), new_role="user", new_is_active=None
    )

    assert repo.events == [("count", True), ("get_by_id", True)]


@pytest.mark.parametrize(
    "change",
    [
        {"new_role": None, "new_is_active": None},
        {"new_role": None, "new_is_active": True},
        {"new_role": UserRole.ADMIN.value, "new_is_active": True},
    ],
)
async def test_operations_not_affecting_platform_admins_do_not_count(change):
    """R-ACC-32: si la operacion no desactiva ni quita el rol admin, no se pide recuento."""
    repo = _CountingRepo(active_admins=2, locked_target=_regular("u-2"))

    await ensure_platform_admin_invariants(repo, actor_id="other", target=_regular("u-2"), **change)

    assert repo.calls == []
    assert repo.events == [("get_by_id", True)]
