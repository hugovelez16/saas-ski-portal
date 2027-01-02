"""Sesion deslizante y rotacion del refresh token (#777).

Cada refresh valido rota la huella (refresh_token_hash) y guarda la anterior en previous_refresh_token_hash.
El token anterior sirve solo durante 60 s (gracia) y sin volver a rotar. Las sesiones tienen tope absoluto
de 90 dias desde created_at, los logins revocan sesiones obsoletas del mismo dispositivo (7 dias) y la
limpieza borra revocadas o caducadas hace mas de 7 dias.

Los tiempos se simulan modificando las columnas de la fila; los tokens se generan en cada test.
"""

import secrets
from datetime import UTC, datetime, timedelta

import auth
import main
import models
from sqlalchemy.orm import sessionmaker
from src.access.infrastructure.user_session_repository import SqlAlchemyUserSessionRepository

from tests.factories import as_user, make_company, make_member, make_user


def _pw() -> str:
    return f"Aa1-{secrets.token_urlsafe(12)}"


def _cookie(resp, name: str) -> str | None:
    """Valor crudo de la cookie `name` emitida en Set-Cookie, o None."""
    for raw in resp.headers.get_list("set-cookie"):
        key, _, rest = raw.partition("=")
        if key.strip() == name:
            return rest.split(";", 1)[0]
    return None


def _set_cookie_line(resp, name: str) -> str | None:
    """Linea Set-Cookie completa de `name`, o None si la respuesta no la emite."""
    for raw in resp.headers.get_list("set-cookie"):
        if raw.partition("=")[0].strip() == name:
            return raw
    return None


def _refresh(client, token: str):
    client.cookies.clear()
    client.cookies.set("refresh_token", token)
    return client.post("/v2/auth/refresh-token")


def _rotated_session(db, user, *, rotated_seconds_ago: float, device_name: str | None = None):
    """Estado tras una rotacion: la fila guarda la huella del token nuevo y la del anterior (old)."""
    old = auth.create_refresh_token({"sub": str(user.id)})
    new = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(db, str(user.id), new, device_name=device_name)
    session.previous_refresh_token_hash = auth.hash_refresh_token(old)
    session.rotated_at = datetime.now(UTC) - timedelta(seconds=rotated_seconds_ago)
    db.commit()
    return session.id, old, new


def _row(db, session_id):
    db.expire_all()
    return db.get(models.UserSession, session_id)


def test_refresh_valido_rota_huella_y_conserva_la_fila(client, db):
    # R-ACC-122: el refresh valido rota la huella sin crear fila nueva.
    user = make_user(db)
    old = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(db, str(user.id), old)
    session.last_active = datetime.now(UTC) - timedelta(days=5)
    session.expires_at = datetime.now(UTC) + timedelta(days=2)
    db.commit()
    session_id = session.id
    created_before = _row(db, session_id).created_at

    resp = _refresh(client, old)

    assert resp.status_code == 200, resp.text
    new = _cookie(resp, "refresh_token")
    assert new and new != old
    row = _row(db, session_id)
    assert row.refresh_token_hash == auth.hash_refresh_token(new)
    assert row.previous_refresh_token_hash == auth.hash_refresh_token(old)
    assert row.rotated_at is not None
    now = datetime.now(UTC)
    assert now - row.last_active < timedelta(minutes=1)
    assert timedelta(days=29, hours=23) < row.expires_at - now <= timedelta(days=30, minutes=1)
    assert row.created_at == created_before
    assert db.query(models.UserSession).filter(models.UserSession.user_id == user.id).count() == 1

    # R-ACC-122: la cookie nueva refresca a su vez.
    assert _refresh(client, new).status_code == 200


def test_refresh_nuevo_conserva_sub_scope_y_cid(client, db):
    # R-ACC-122: el refresh rotado mantiene sub, scope y cid del anterior; su exp es de ~30 dias.
    password = _pw()
    company = make_company(db)
    user = make_user(db, password=password)
    make_member(db, user, company, role="worker")

    login = client.post(
        "/v2/auth/token",
        data={"username": user.email, "password": password, "company_id": str(company.id)},
    )
    assert login.status_code == 200, login.text
    old = _cookie(login, "refresh_token")
    old_claims = auth.jwt.get_unverified_claims(old)
    assert old_claims["cid"] == str(company.id)

    resp = _refresh(client, old)

    assert resp.status_code == 200, resp.text
    new = _cookie(resp, "refresh_token")
    assert new is not None, "el refresh no emite la cookie refresh_token rotada"
    new_claims = auth.jwt.get_unverified_claims(new)
    assert new_claims["sub"] == old_claims["sub"]
    assert new_claims["scope"] == old_claims["scope"]
    assert new_claims["cid"] == old_claims["cid"]
    remaining = datetime.fromtimestamp(new_claims["exp"], UTC) - datetime.now(UTC)
    assert timedelta(days=29, hours=23) < remaining <= timedelta(days=30, minutes=1)


def test_token_anterior_en_gracia_responde_200_sin_rotar(client, db):
    # R-ACC-122: el token anterior dentro de la gracia sirve sin cambiar la huella ni emitir refresh.
    user = make_user(db)
    session_id, old, new = _rotated_session(db, user, rotated_seconds_ago=50)
    hash_before = _row(db, session_id).refresh_token_hash

    resp = _refresh(client, old)

    assert resp.status_code == 200, resp.text
    assert _set_cookie_line(resp, "refresh_token") is None
    assert _set_cookie_line(resp, "access_token") is not None
    assert _row(db, session_id).refresh_token_hash == hash_before
    assert _refresh(client, new).status_code == 200


def test_token_anterior_fuera_de_gracia_responde_401_y_sesion_sigue_activa(client, db):
    # R-ACC-122: a partir de 61 s el token anterior no sirve, pero la fila sigue viva.
    user = make_user(db)
    session_id, old, new = _rotated_session(db, user, rotated_seconds_ago=61)

    resp = _refresh(client, old)

    assert resp.status_code == 401, resp.text
    row = _row(db, session_id)
    assert row.is_active is True and row.revoked_at is None
    assert _refresh(client, new).status_code == 200


def test_token_dos_rotaciones_atras_responde_401_aunque_sea_reciente(client, db):
    # R-ACC-122: solo se guarda la huella de la rotacion anterior; dos rotaciones atras no vale.
    user = make_user(db)
    first = auth.create_refresh_token({"sub": str(user.id)})
    second = auth.create_refresh_token({"sub": str(user.id)})
    third = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(db, str(user.id), third)
    session.previous_refresh_token_hash = auth.hash_refresh_token(second)
    session.rotated_at = datetime.now(UTC) - timedelta(seconds=3)
    db.commit()

    resp = _refresh(client, first)

    assert resp.status_code == 401, resp.text
    assert _refresh(client, third).status_code == 200


def test_sesion_con_tope_absoluto_de_91_dias_responde_401(client, db):
    # R-ACC-123: created_at mas de 90 dias atras invalida la sesion aunque expires_at sea futuro.
    user = make_user(db)
    token = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(
        db, str(user.id), token, expires_at=datetime.now(UTC) + timedelta(days=20)
    )
    session.created_at = datetime.now(UTC) - timedelta(days=91)
    db.commit()

    resp = _refresh(client, token)

    assert resp.status_code == 401, resp.text


def test_sesion_con_89_dias_sigue_siendo_valida(client, db):
    # R-ACC-123: 89 dias desde created_at todavia esta dentro de los 90 permitidos.
    user = make_user(db)
    token = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(
        db, str(user.id), token, expires_at=datetime.now(UTC) + timedelta(days=20)
    )
    session.created_at = datetime.now(UTC) - timedelta(days=89)
    db.commit()

    resp = _refresh(client, token)

    assert resp.status_code == 200, resp.text


def test_sesion_caducada_por_tope_absoluto_no_aparece_en_listado(client, db):
    # R-ACC-123: GET /v2/auth/sessions no lista la sesion de 91 dias, si la de 89.
    user = make_user(db)
    old_token = auth.create_refresh_token({"sub": str(user.id)})
    old_session = auth.create_session(
        db, str(user.id), old_token, expires_at=datetime.now(UTC) + timedelta(days=20)
    )
    old_session.created_at = datetime.now(UTC) - timedelta(days=91)
    recent_token = auth.create_refresh_token({"sub": str(user.id)})
    recent_session = auth.create_session(
        db, str(user.id), recent_token, expires_at=datetime.now(UTC) + timedelta(days=20)
    )
    recent_session.created_at = datetime.now(UTC) - timedelta(days=89)
    db.commit()
    old_id, recent_id = str(old_session.id), str(recent_session.id)

    as_user(client, user)
    resp = client.get("/v2/auth/sessions")

    assert resp.status_code == 200, resp.text
    listed = {str(item["id"]) for item in resp.json()}
    assert recent_id in listed
    assert old_id not in listed


def test_sesion_revocada_bloquea_token_vigente_y_token_en_gracia(client, db):
    # R-ACC-122: una sesion revocada no sirve ni con el token vigente ni con el anterior.
    user = make_user(db)
    session_id, old, new = _rotated_session(db, user, rotated_seconds_ago=5)
    row = _row(db, session_id)
    row.is_active = False
    row.revoked_at = datetime.now(UTC)
    db.commit()

    assert _refresh(client, new).status_code == 401
    assert _refresh(client, old).status_code == 401


def test_logout_con_token_anterior_en_gracia_revoca_la_fila(client, db):
    # R-ACC-122: cerrar sesion con el token anterior dentro de la gracia revoca la fila.
    user = make_user(db)
    session_id, old, _new = _rotated_session(db, user, rotated_seconds_ago=5)
    client.cookies.clear()
    client.cookies.set("refresh_token", old)

    resp = client.post("/v2/auth/logout")

    assert resp.status_code == 200, resp.text
    row = _row(db, session_id)
    assert row.is_active is False
    assert row.revoked_at is not None


def _session_with_last_active(db, user, device_name: str, days: int) -> str:
    token = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(db, str(user.id), token, device_name=device_name)
    session.last_active = datetime.now(UTC) - timedelta(days=days)
    db.commit()
    return session.id


def test_login_revoca_sesion_obsoleta_del_mismo_dispositivo(client, db):
    # R-ACC-124: al emitir sesion se revoca la del mismo device_name inactiva
    # mas de 7 dias. Se conservan: mismo device hace 6 dias, otro device, y otro usuario con mismo device.
    password = _pw()
    user = make_user(db, password=password)
    other_user = make_user(db)
    stale_same = _session_with_last_active(db, user, "X", days=8)
    fresh_same = _session_with_last_active(db, user, "X", days=6)
    other_device = _session_with_last_active(db, user, "Y", days=8)
    foreign_same = _session_with_last_active(db, other_user, "X", days=8)

    resp = client.post(
        "/v2/auth/token",
        data={"username": user.email, "password": password},
        headers={"User-Agent": "X"},
    )

    assert resp.status_code == 200, resp.text
    revoked = _row(db, stale_same)
    assert revoked.is_active is False and revoked.revoked_at is not None
    for kept_id in (fresh_same, other_device, foreign_same):
        assert _row(db, kept_id).is_active is True


async def test_revoke_stale_for_device_con_nombre_vacio_devuelve_cero(db):
    # R-ACC-124: un device_name vacio no revoca nada y no toca filas con device_name NULL.
    user = make_user(db)
    token = auth.create_refresh_token({"sub": str(user.id)})
    session = auth.create_session(db, str(user.id), token, device_name=None)
    session.last_active = datetime.now(UTC) - timedelta(days=8)
    db.commit()
    session_id = session.id
    repo = SqlAlchemyUserSessionRepository(db)

    revoked = await repo.revoke_stale_for_device(user_id=str(user.id), device_name="")

    assert revoked == 0
    row = _row(db, session_id)
    assert row.is_active is True and row.revoked_at is None


def test_cambio_de_contrasena_con_token_en_gracia_conserva_sesion_actual(client, db):
    # R-ACC-82, R-ACC-122: con el token anterior en gracia, la sesion actual sigue activa y las demas
    # quedan revocadas (incluidas las que no tienen huella anterior y las ya rotadas).
    current_password, new_password = _pw(), _pw()
    user = make_user(db, password=current_password)
    current_id, old, _new = _rotated_session(db, user, rotated_seconds_ago=5)
    plain = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))
    already_rotated = auth.create_session(db, str(user.id), auth.create_refresh_token({"sub": str(user.id)}))
    already_rotated.previous_refresh_token_hash = auth.hash_refresh_token(
        auth.create_refresh_token({"sub": str(user.id)})
    )
    already_rotated.rotated_at = datetime.now(UTC) - timedelta(days=1)
    db.commit()
    plain_id, rotated_id = plain.id, already_rotated.id

    as_user(client, user)
    client.cookies.set("refresh_token", old)
    resp = client.post(
        "/v2/me/change-password",
        json={"current_password": current_password, "new_password": new_password},
    )

    assert resp.status_code == 200, resp.text
    current = _row(db, current_id)
    assert current.is_active is True and current.revoked_at is None
    for other_id in (plain_id, rotated_id):
        other = _row(db, other_id)
        assert other.is_active is False and other.revoked_at is not None


async def test_rotate_in_place_es_atomico_y_touch_respeta_la_gracia(db):
    # R-ACC-122, carrera: dos peticiones con el mismo token. Solo la primera rota; la segunda ve la gracia.
    user = make_user(db)
    old = auth.create_refresh_token({"sub": str(user.id)})
    new = auth.create_refresh_token({"sub": str(user.id)})
    other_new = auth.create_refresh_token({"sub": str(user.id)})
    auth.create_session(db, str(user.id), old)
    repo = SqlAlchemyUserSessionRepository(db)

    first = await repo.rotate_in_place(refresh_token=old, new_refresh_token=new)
    second = await repo.rotate_in_place(refresh_token=old, new_refresh_token=other_new)

    assert first is True
    assert second is False
    row = db.query(models.UserSession).filter(models.UserSession.user_id == user.id).one()
    db.refresh(row)
    assert row.refresh_token_hash == auth.hash_refresh_token(new)
    assert await repo.touch_within_grace(old) is True

    row.rotated_at = datetime.now(UTC) - timedelta(seconds=61)
    db.commit()
    assert await repo.touch_within_grace(old) is False


def test_token_de_suplantacion_no_rota_la_huella(client, db):
    # R-ACC-122: un refresh con scope impersonated responde 401 y no cambia la huella.
    user = make_user(db)
    token = auth.create_refresh_token({"sub": str(user.id), "scope": "impersonated"})
    session = auth.create_session(db, str(user.id), token)
    session_id = session.id
    hash_before = _row(db, session_id).refresh_token_hash

    resp = _refresh(client, token)

    assert resp.status_code == 401, resp.text
    row = _row(db, session_id)
    assert row.refresh_token_hash == hash_before
    assert row.previous_refresh_token_hash is None


def test_limpieza_borra_solo_revocadas_o_caducadas_hace_mas_de_7_dias(db, monkeypatch):
    # R-ACC-125: borra revocadas o caducadas hace mas de 7 dias; conserva las recientes y las vivas.
    user = make_user(db)
    now = datetime.now(UTC)

    def _make(*, last_active_days: int, revoked_days: int | None = None, expires_days: int | None = None):
        token = auth.create_refresh_token({"sub": str(user.id)})
        expires_at = now - timedelta(days=expires_days) if expires_days is not None else now + timedelta(days=20)
        session = auth.create_session(db, str(user.id), token, expires_at=expires_at)
        session.last_active = now - timedelta(days=last_active_days)
        if revoked_days is not None:
            session.is_active = False
            session.revoked_at = now - timedelta(days=revoked_days)
        db.commit()
        return session.id

    revoked_old = _make(last_active_days=8, revoked_days=8)
    expired_old = _make(last_active_days=8, expires_days=8)
    revoked_recent = _make(last_active_days=6, revoked_days=6)
    expired_recent = _make(last_active_days=6, expires_days=6)
    alive_inactive = _make(last_active_days=40)

    factory = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
    monkeypatch.setattr(main, "SessionLocal", factory)
    main.perform_session_cleanup()

    for deleted_id in (revoked_old, expired_old):
        assert _row(db, deleted_id) is None
    for kept_id in (revoked_recent, expired_recent, alive_inactive):
        assert _row(db, kept_id) is not None
