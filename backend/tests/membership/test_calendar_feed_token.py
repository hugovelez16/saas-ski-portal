"""Token del feed iCal por membresia (issue #128): dominio y casos de uso con fakes en memoria.

Ningun test toca la base de datos. Los fakes implementan los puertos de membresia, token y auditoria.
"""

import hashlib
import secrets
import uuid
from dataclasses import fields
from datetime import UTC, datetime

import pytest
from src.membership.application.use_cases.create_calendar_feed_token import (
    CalendarFeedTokenCreated,
    CreateCalendarFeedTokenUseCase,
)
from src.membership.application.use_cases.get_calendar_feed_token_status import (
    CalendarFeedTokenStatus,
    GetCalendarFeedTokenStatusUseCase,
)
from src.membership.application.use_cases.revoke_calendar_feed_token import RevokeCalendarFeedTokenUseCase
from src.membership.domain.entities.calendar_feed_token import (
    CalendarFeedToken,
    generate_calendar_feed_token,
    hash_calendar_feed_token,
)
from src.membership.domain.entities.company_member import CompanyMember
from src.shared.domain.domain_exceptions import EntityNotFoundException, InactiveMembershipException

ACCION_CREADO = "calendar_feed.token_created"
ACCION_REVOCADO = "calendar_feed.token_revoked"


class _FakeMemberRepo:
    """Devuelve la membresia configurada (o None) desde get_active_membership."""

    def __init__(self, membership: CompanyMember | None):
        self.membership = membership

    async def get_active_membership(self, user_id: str, company_id: str):
        return self.membership


class _FakeTokenRepo:
    def __init__(self):
        self.rows: dict[tuple[str, str], CalendarFeedToken] = {}
        self.commits = 0

    async def get(self, user_id: str, company_id: str):
        return self.rows.get((user_id, company_id))

    async def save(self, token: CalendarFeedToken):
        self.rows[(token.user_id, token.company_id)] = token
        return token

    async def delete(self, user_id: str, company_id: str) -> bool:
        return self.rows.pop((user_id, company_id), None) is not None

    async def commit(self) -> None:
        self.commits += 1


class _FakeAudit:
    def __init__(self):
        self.events: list[dict] = []

    async def record(self, **kwargs):
        self.events.append(kwargs)


def _membresia(user_id: str, company_id: str, *, is_active: bool = True) -> CompanyMember:
    return CompanyMember(user_id=user_id, company_id=company_id, is_active=is_active)


def _ids() -> tuple[str, str]:
    return str(uuid.uuid4()), str(uuid.uuid4())


def _fila_previa(user_id: str, company_id: str) -> CalendarFeedToken:
    """Token ya existente en el repo; el hash se calcula sobre un token efimero descartado."""
    return CalendarFeedToken(
        user_id=user_id,
        company_id=company_id,
        token_hash=hash_calendar_feed_token(secrets.token_urlsafe(32)),
        created_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC),
    )


def _caso_crear(membership, token_repo, audit):
    return CreateCalendarFeedTokenUseCase(member_repo=_FakeMemberRepo(membership), token_repo=token_repo, audit=audit)


def _caso_revocar(membership, token_repo, audit):
    return RevokeCalendarFeedTokenUseCase(member_repo=_FakeMemberRepo(membership), token_repo=token_repo, audit=audit)


def _caso_estado(membership, token_repo):
    return GetCalendarFeedTokenStatusUseCase(member_repo=_FakeMemberRepo(membership), token_repo=token_repo)


# ---------------------------------------------------------------- dominio: hash y generacion


def test_hash_es_sha256_hexadecimal_del_token():
    """R-ACC-97, #128 (seccion 3): el hash del token es sha256 hexdigest del texto en claro."""
    raw = secrets.token_urlsafe(32)

    assert hash_calendar_feed_token(raw) == hashlib.sha256(raw.encode()).hexdigest()
    assert len(hash_calendar_feed_token(raw)) == 64


def test_generate_devuelve_par_token_y_hash_coherentes():
    """R-ACC-97, #128 (seccion 3): generate_calendar_feed_token devuelve (token, hash(token)) y tokens distintos."""
    raw, token_hash = generate_calendar_feed_token()
    otro_raw, _ = generate_calendar_feed_token()

    assert token_hash == hash_calendar_feed_token(raw)
    assert len(raw) >= 43  # secrets.token_urlsafe(32)
    assert raw != otro_raw


# ---------------------------------------------------------------- crear


async def test_crear_devuelve_token_en_claro_y_guarda_solo_el_hash():
    """R-ACC-97, #128 (seccion 3, crear): el token sale en claro una vez; el repo guarda solo su hash."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()

    created = await _caso_crear(_membresia(user_id, company_id), repo, audit).execute(
        user_id=user_id, company_id=company_id
    )

    assert isinstance(created, CalendarFeedTokenCreated)
    assert created.created_at.tzinfo is not None
    fila = repo.rows[(user_id, company_id)]
    assert fila.token_hash == hash_calendar_feed_token(created.token)
    assert created.token not in repr(repo.rows)


async def test_crear_hace_un_solo_commit():
    """R-AUD-01, R-AUD-33, #128 (seccion 3, crear, paso 5): token y auditoria se confirman en una transaccion."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()

    await _caso_crear(_membresia(user_id, company_id), repo, _FakeAudit()).execute(
        user_id=user_id, company_id=company_id
    )

    assert repo.commits == 1


async def test_regenerar_sustituye_el_hash_y_audita_regenerated_true():
    """R-ACC-97, R-ACC-99, R-AUD-33, #128 (seccion 3, crear): crear con token previo sustituye el hash y marca regenerated=True."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()
    caso = _caso_crear(_membresia(user_id, company_id), repo, audit)

    primero = await caso.execute(user_id=user_id, company_id=company_id)
    hash_anterior = repo.rows[(user_id, company_id)].token_hash
    segundo = await caso.execute(user_id=user_id, company_id=company_id)

    assert segundo.token != primero.token
    assert repo.rows[(user_id, company_id)].token_hash != hash_anterior
    assert hash_calendar_feed_token(primero.token) not in repr(repo.rows)
    assert audit.events[0]["new_value"] == {"regenerated": False}
    assert audit.events[1]["new_value"] == {"regenerated": True}
    assert repo.commits == 2


# ---------------------------------------------------------------- revocar


async def test_revocar_borra_la_fila_y_audita_token_revoked():
    """R-ACC-99, R-AUD-34, #128 (seccion 3, revocar): revocar borra la fila y deja auditoria token_revoked."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()
    await _caso_crear(_membresia(user_id, company_id), repo, audit).execute(user_id=user_id, company_id=company_id)

    await _caso_revocar(_membresia(user_id, company_id), repo, audit).execute(user_id=user_id, company_id=company_id)

    assert (user_id, company_id) not in repo.rows
    assert audit.events[-1]["action"] == ACCION_REVOCADO
    assert repo.commits == 2


async def test_revocar_sin_token_lanza_404_y_no_audita():
    """R-ACC-99, #128 (seccion 3, revocar): sin token activo, EntityNotFoundException y sin auditoria."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()

    with pytest.raises(EntityNotFoundException):
        await _caso_revocar(_membresia(user_id, company_id), repo, audit).execute(
            user_id=user_id, company_id=company_id
        )

    assert audit.events == []
    assert repo.commits == 0


# ---------------------------------------------------------------- auditoria


@pytest.mark.parametrize("accion", ["crear", "revocar"])
async def test_cada_accion_audita_una_sola_vez_con_los_campos_correctos(accion):
    """R-AUD-33, R-AUD-34, #128 (seccion 2): una auditoria por accion con actor, empresa y usuario objetivo correctos."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()
    membresia = _membresia(user_id, company_id)
    if accion == "revocar":
        repo.rows[(user_id, company_id)] = _fila_previa(user_id, company_id)
        esperada = ACCION_REVOCADO
        ejecutar = _caso_revocar(membresia, repo, audit).execute(user_id=user_id, company_id=company_id)
    else:
        esperada = ACCION_CREADO
        ejecutar = _caso_crear(membresia, repo, audit).execute(user_id=user_id, company_id=company_id)

    resultado = await ejecutar

    assert len(audit.events) == 1
    evento = audit.events[0]
    assert evento["action"] == esperada
    assert evento["actor_id"] == user_id
    assert evento["company_id"] == company_id
    assert evento["target_user_id"] == user_id
    if accion == "crear":
        token = resultado.token
        assert token not in repr(audit.events)
        assert repo.rows[(user_id, company_id)].token_hash not in repr(audit.events)
        assert hash_calendar_feed_token(token) not in repr(audit.events)


# ---------------------------------------------------------------- membresia inactiva


@pytest.mark.parametrize(
    "membresia_factory",
    [
        pytest.param(lambda u, c: None, id="sin_membresia"),
        pytest.param(lambda u, c: _membresia(u, c, is_active=False), id="membresia_inactiva"),
        pytest.param(lambda u, c: _membresia(str(uuid.uuid4()), c), id="membresia_de_otro_usuario"),
        pytest.param(lambda u, c: _membresia(u, str(uuid.uuid4())), id="membresia_de_otra_empresa"),
    ],
)
@pytest.mark.parametrize("accion", ["crear", "revocar", "estado"])
async def test_sin_membresia_activa_lanza_inactive_sin_guardar_ni_auditar(membresia_factory, accion):
    """R-MEM-08, R-ACC-99, #128 (seccion 3): sin membresia activa del usuario en la empresa, InactiveMembershipException."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    audit = _FakeAudit()
    previa = _fila_previa(user_id, company_id)
    repo.rows[(user_id, company_id)] = previa
    membresia = membresia_factory(user_id, company_id)

    if accion == "crear":
        caso = _caso_crear(membresia, repo, audit)
        ejecutar = caso.execute(user_id=user_id, company_id=company_id)
    elif accion == "revocar":
        caso = _caso_revocar(membresia, repo, audit)
        ejecutar = caso.execute(user_id=user_id, company_id=company_id)
    else:
        caso = _caso_estado(membresia, repo)
        ejecutar = caso.execute(user_id=user_id, company_id=company_id)

    with pytest.raises(InactiveMembershipException):
        await ejecutar

    assert repo.rows[(user_id, company_id)] is previa
    assert audit.events == []
    assert repo.commits == 0


# ---------------------------------------------------------------- estado


async def test_estado_sin_token_devuelve_inactivo_y_sin_fecha():
    """R-ACC-99, #128 (seccion 3, estado): sin token, active False y created_at None."""
    user_id, company_id = _ids()

    estado = await _caso_estado(_membresia(user_id, company_id), _FakeTokenRepo()).execute(
        user_id=user_id, company_id=company_id
    )

    assert isinstance(estado, CalendarFeedTokenStatus)
    assert estado.active is False
    assert estado.created_at is None


async def test_estado_devuelve_active_y_created_at_sin_token_ni_hash():
    """R-ACC-99, R-ACC-97, #128 (seccion 3, estado): con token, active True y created_at; nunca el token ni el hash."""
    user_id, company_id = _ids()
    repo = _FakeTokenRepo()
    created = await _caso_crear(_membresia(user_id, company_id), repo, _FakeAudit()).execute(
        user_id=user_id, company_id=company_id
    )

    estado = await _caso_estado(_membresia(user_id, company_id), repo).execute(user_id=user_id, company_id=company_id)

    assert estado.active is True
    assert estado.created_at == repo.rows[(user_id, company_id)].created_at
    assert {f.name for f in fields(estado)} == {"active", "created_at"}
    assert created.token not in repr(estado)
    assert repo.rows[(user_id, company_id)].token_hash not in repr(estado)
