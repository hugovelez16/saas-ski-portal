"""Rotacion atomica de sesiones en `SqlAlchemyUserSessionRepository` (#227, R-ACC-38)."""

import auth
import models
import pytest
from sqlalchemy.exc import OperationalError
from src.access.infrastructure.user_session_repository import SqlAlchemyUserSessionRepository

from tests.factories import make_user


def _refresh_for(user) -> str:
    return auth.create_refresh_token(data={"sub": str(user.id)})


async def test_rotate_revokes_old_session_and_activates_new_one(db):
    """R-ACC-38: rotate revoca la sesion del refresh antiguo y deja activa la nueva, en una sola operacion."""
    user = make_user(db)
    old_refresh = _refresh_for(user)
    auth.create_session(db, user_id=str(user.id), refresh_token=old_refresh, device_name="Firefox")
    new_refresh = _refresh_for(user)
    repo = SqlAlchemyUserSessionRepository(db)

    new_session = await repo.rotate(
        old_refresh_token=old_refresh,
        user_id=str(user.id),
        refresh_token=new_refresh,
        device_name="Firefox",
        ip_address="10.0.0.2",
    )

    assert new_session.is_active is True
    assert new_session.user_id == str(user.id)
    assert auth.get_session_by_token(db, old_refresh) is None
    assert auth.get_session_by_token(db, new_refresh) is not None


async def test_rotate_returns_none_and_creates_nothing_when_old_session_is_revoked(db):
    """R-ACC-127: rotate sobre una sesion ya cerrada devuelve None y no crea ninguna fila."""
    user = make_user(db)
    old_refresh = _refresh_for(user)
    auth.create_session(db, user_id=str(user.id), refresh_token=old_refresh, device_name="Firefox")
    auth.revoke_session(db, old_refresh)
    rows_before = db.query(models.UserSession).count()

    result = await SqlAlchemyUserSessionRepository(db).rotate(
        old_refresh_token=old_refresh,
        user_id=str(user.id),
        refresh_token=_refresh_for(user),
        device_name="Firefox",
        ip_address=None,
    )

    assert result is None
    assert db.query(models.UserSession).count() == rows_before


async def test_rotate_rolls_back_and_keeps_old_session_when_commit_fails(db, monkeypatch):
    """R-ACC-38: si el commit de la rotacion falla, rotate propaga el error y hace rollback:
    la sesion antigua sigue activa y la nueva no llega a existir."""
    user = make_user(db)
    old_refresh = _refresh_for(user)
    auth.create_session(db, user_id=str(user.id), refresh_token=old_refresh, device_name="Firefox")
    new_refresh = _refresh_for(user)
    repo = SqlAlchemyUserSessionRepository(db)
    rollbacks: list[bool] = []
    real_rollback = db.rollback

    def _failing_commit():
        raise OperationalError("COMMIT", {}, Exception("fallo simulado en el commit"))

    def _tracking_rollback():
        rollbacks.append(True)
        real_rollback()

    monkeypatch.setattr(db, "commit", _failing_commit)
    monkeypatch.setattr(db, "rollback", _tracking_rollback)

    with pytest.raises(OperationalError):
        await repo.rotate(
            old_refresh_token=old_refresh,
            user_id=str(user.id),
            refresh_token=new_refresh,
            device_name="Firefox",
            ip_address=None,
        )

    assert rollbacks, "rotate debe hacer rollback cuando el commit falla"
    monkeypatch.undo()
    assert auth.get_session_by_token(db, old_refresh) is not None
    assert auth.get_session_by_token(db, new_refresh) is None
