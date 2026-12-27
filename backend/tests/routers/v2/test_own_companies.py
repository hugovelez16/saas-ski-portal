"""
Pruebas HTTP de los trabajos propios (#495): alta por autoservicio (POST /v2/me/companies) y renombrado
por el worker unico de una empresa autonoma (PUT /v2/companies/{id}/name).

Reglas: R-EMP-06 (alta de trabajos propios por usuarios no PA), R-EMP-07 (renombrado por el PA o por el
worker unico de una autonoma) y R-EMP-52 (maximo de 5 trabajos propios activos).

Se usan el TestClient (`client`), la sesion `db` y las fabricas de tests/factories.py; no se mockea la logica.
"""

import uuid
from types import SimpleNamespace

import models
import pytest
from audit import AuditAction
from src.access.infrastructure.user_repository import SqlAlchemyUserRepository
from src.membership.infrastructure.company_member_repository import SqlAlchemyCompanyMemberRepository

from tests.factories import as_user, make_company, make_member, make_user

ME_COMPANIES = "/v2/me/companies"
COMPANIES = "/v2/companies"
SWITCH_SCOPE = "/v2/auth/switch-scope"

MSG_MAX_OWN = "Has alcanzado el maximo de 5 trabajos propios activos"
MSG_SWITCH_COMPANY = "Cambia a esta empresa para gestionarla"

DEFINITIONS_OWN = {
    "por_horas": {"unit": "hours", "label": "Por horas", "options": [], "is_active": True},
    "por_dias": {"unit": "days", "label": "Por dias", "options": [], "is_active": True},
    "fijo": {"unit": "fixed", "label": "Fijo", "options": [], "is_active": True},
}


# --- Fixtures y helpers ---


def _own(db, user, *, is_managed=False, is_active=True, role="worker", membership_active=True, others=False):
    """Crea una empresa con `user` como miembro. `others` anade otro worker activo (empresa compartida)."""
    company = make_company(db, is_managed=is_managed, is_active=is_active)
    make_member(db, user, company, role=role, is_active=membership_active)
    if others:
        make_member(db, make_user(db), company, role="worker")
    return company


def _create(client, name="Escuela Sierra"):
    return client.post(ME_COMPANIES, json={"name": name})


def _rename(client, company_id, name):
    return client.put(f"{COMPANIES}/{company_id}/name", json={"name": name})


def _counts(db):
    """Numero de empresas, membresias y filas de auditoria."""
    db.expire_all()
    return (
        db.query(models.Company).count(),
        db.query(models.CompanyMember).count(),
        db.query(models.AuditLog).count(),
    )


def _rows(db, action, **filters):
    db.expire_all()
    query = db.query(models.AuditLog).filter(models.AuditLog.action == action)
    for column, value in filters.items():
        query = query.filter(getattr(models.AuditLog, column) == value)
    return query.all()


def _company_row(db, company_id):
    db.expire_all()
    return db.get(models.Company, company_id)


@pytest.fixture
def worker_unico(db):
    """Worker unico activo de una empresa autonoma."""
    user = make_user(db)
    return SimpleNamespace(user=user, company=_own(db, user))


# --- A. POST /v2/me/companies: alta por autoservicio ---


def test_alta_propia_crea_empresa_autonoma_con_tipos_y_membresia_worker(client, db):
    # R-EMP-06 (#495) (alta propia): empresa no gestionada y activa, tax_config {}, tres tipos y un worker activo.
    user = make_user(db)
    as_user(client, user)

    resp = _create(client, "  Escuela Sierra  ")

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert set(body) == {"id", "name", "role"}
    assert body["name"] == "Escuela Sierra"
    assert body["role"] == "worker"
    company = _company_row(db, uuid.UUID(body["id"]))
    assert company.is_managed is False
    assert company.is_active is True
    assert company.tax_config == {}
    assert company.worklog_definitions == DEFINITIONS_OWN
    members = db.query(models.CompanyMember).filter(models.CompanyMember.company_id == company.id).all()
    assert len(members) == 1
    assert members[0].user_id == user.id
    assert members[0].role == "worker"
    assert members[0].is_active is True
    assert members[0].sort_order == 1000
    assert members[0].is_gross is False


def _usuario_sin_empresa(db):
    return make_user(db)


def _usuario_worker_gestionada(db):
    user = make_user(db)
    _own(db, user, is_managed=True)
    return user


def _usuario_manager_escuela(db):
    user = make_user(db)
    _own(db, user, is_managed=True, role="manager")
    return user


PERFILES_ALTA = {
    "sin_empresa": _usuario_sin_empresa,
    "worker_gestionada": _usuario_worker_gestionada,
    "manager_escuela": _usuario_manager_escuela,
}


@pytest.mark.parametrize("perfil", list(PERFILES_ALTA))
def test_alta_propia_sirve_a_usuarios_no_pa(client, db, perfil):
    # R-EMP-06 (#495): sirve a usuario sin empresa, worker de gestionada y manager de escuela.
    as_user(client, PERFILES_ALTA[perfil](db))
    resp = _create(client)
    assert resp.status_code == 201, resp.text
    assert resp.json()["role"] == "worker"


def test_alta_propia_audita_company_created_y_member_added_sin_user_registered(client, db):
    # R-EMP-06 (#495) (auditoria): COMPANY_CREATED y MEMBER_ADDED con marca self_service_company; nunca USER_REGISTERED.
    user = make_user(db)
    as_user(client, user)
    cid = uuid.UUID(_create(client).json()["id"])

    created = _rows(db, AuditAction.COMPANY_CREATED, company_id=cid)
    added = _rows(db, AuditAction.MEMBER_ADDED, company_id=cid)
    assert len(created) == 1
    assert len(added) == 1
    assert created[0].actor_user_id == user.id
    assert added[0].actor_user_id == user.id
    assert added[0].target_user_id == user.id
    assert created[0].extra_data.get("source") == "self_service_company"
    assert added[0].extra_data.get("source") == "self_service_company"
    assert _rows(db, AuditAction.USER_REGISTERED) == []


def _pa_normal(client, db):
    as_user(client, make_user(db, role="admin"))


def _pa_ver_como(client, db):
    pa = make_user(db, role="admin")
    as_user(client, pa, make_company(db, is_managed=True), claims={"view_as": "manager"})


def _suplantacion(client, db):
    pa = make_user(db, role="admin")
    as_user(client, make_user(db), scope="impersonated", claims={"admin_user_id": str(pa.id)})


@pytest.mark.parametrize("preparar", [_pa_normal, _pa_ver_como, _suplantacion], ids=["pa", "ver_como", "suplantacion"])
def test_pa_ver_como_y_suplantacion_no_dan_de_alta_empresas(client, db, preparar):
    # R-EMP-06 (#495): solo usuarios normales dan de alta trabajos propios; PA, ver como y suplantacion: 403 sin efectos.
    preparar(client, db)
    before = _counts(db)
    assert _create(client).status_code == 403
    assert _counts(db) == before


def test_alta_propia_sin_autenticar_responde_401(client, db):
    # R-EMP-06 (#495): sin token no hay alta.
    before = _counts(db)
    client.cookies.clear()
    assert _create(client).status_code == 401
    assert _counts(db) == before


def test_sexta_empresa_propia_activa_responde_409_sin_efectos(client, db):
    # R-EMP-52 (#495) (limite de 5 trabajos propios activos): con 5 activos la sexta da 409 sin efectos.
    user = make_user(db)
    for _ in range(5):
        _own(db, user)
    as_user(client, user)
    before = _counts(db)

    resp = _create(client)

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_MAX_OWN
    assert _counts(db) == before


def test_quinta_empresa_propia_se_permite_con_cuatro_activas(client, db):
    # R-EMP-52 (#495) (limite): con cuatro trabajos propios activos la quinta se crea.
    user = make_user(db)
    for _ in range(4):
        _own(db, user)
    as_user(client, user)
    assert _create(client).status_code == 201


def test_empresa_del_alta_publica_cuenta_para_el_limite(client, db):
    # R-EMP-52 (#495) (limite): la empresa creada por el alta publica cuenta; la sexta da 409.
    user = make_user(db)
    for _ in range(4):
        _own(db, user)
    as_user(client, user)
    assert _create(client).status_code == 201
    resp = _create(client)
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MSG_MAX_OWN


_NO_CUENTAN = {
    "gestionada": lambda db, user: _own(db, user, is_managed=True),
    "suspendida": lambda db, user: _own(db, user, is_active=False),
    "membresia_inactiva": lambda db, user: _own(db, user, membership_active=False),
    "autonoma_con_otro_miembro": lambda db, user: _own(db, user, others=True),
    "manager_de_autonoma": lambda db, user: _own(db, user, role="manager"),
    "de_otro_usuario": lambda db, user: _own(db, make_user(db)),
}


@pytest.mark.parametrize("tipo", list(_NO_CUENTAN))
def test_empresas_que_no_cuentan_no_agotan_el_limite(client, db, tipo):
    # R-EMP-52 (#495): gestionadas, suspendidas, membresias inactivas, autonomas compartidas, de manager o ajenas no cuentan.
    user = make_user(db)
    for _ in range(5):
        _NO_CUENTAN[tipo](db, user)
    as_user(client, user)
    assert _create(client).status_code == 201


def test_alta_propia_bloquea_la_fila_del_usuario_antes_de_contar(client, db, monkeypatch):
    # R-EMP-52 (#495): el alta pide FOR UPDATE sobre la fila del usuario antes de contar sus trabajos propios.
    # Sin el bloqueo, dos altas simultaneas leen el mismo conteo y superan el maximo. Las llamadas se registran
    # envolviendo los metodos originales. En SQLite FOR UPDATE no bloquea nada, asi que el test comprueba el
    # contrato de llamadas (for_update=True y orden), no el bloqueo real de PostgreSQL.
    eventos: list[tuple] = []
    get_by_id_original = SqlAlchemyUserRepository.get_by_id
    list_original = SqlAlchemyCompanyMemberRepository.list_companies_by_user

    async def _get_by_id_registrado(self, user_id, *, for_update=False):
        eventos.append(("get_by_id", str(user_id), for_update))
        return await get_by_id_original(self, user_id, for_update=for_update)

    async def _list_registrado(self, user_id, is_active=None):
        eventos.append(("list_companies_by_user", str(user_id), is_active))
        return await list_original(self, user_id, is_active=is_active)

    monkeypatch.setattr(SqlAlchemyUserRepository, "get_by_id", _get_by_id_registrado)
    monkeypatch.setattr(SqlAlchemyCompanyMemberRepository, "list_companies_by_user", _list_registrado)

    user = make_user(db)
    as_user(client, user)
    assert _create(client).status_code == 201

    uid = str(user.id)
    bloqueos = [i for i, e in enumerate(eventos) if e == ("get_by_id", uid, True)]
    conteos = [i for i, e in enumerate(eventos) if e[0] == "list_companies_by_user" and e[1] == uid]
    assert len(bloqueos) == 1, eventos
    assert conteos, eventos
    # Si se quita for_update=True, la llamada queda como ("get_by_id", uid, False) y falla la aserción anterior.
    # Si el bloqueo se moviera despues del conteo, falla la comparacion de orden.
    assert bloqueos[0] < conteos[0], eventos


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"name": None},
        {"name": ""},
        {"name": "   "},
        {"name": "x" * 121},
        {"name": "Escuela", "is_managed": True},
        {"name": "Escuela", "platform_settings": {"plan": "pro"}},
        {"name": "Escuela", "user_id": str(uuid.uuid4())},
    ],
    ids=["sin_name", "null", "vacio", "espacios", "121_caracteres", "is_managed", "platform_settings", "user_id"],
)
def test_alta_propia_valida_el_cuerpo(client, db, body):
    # R-EMP-06 (#495): nombre obligatorio de 1 a 120 caracteres tras recortar y sin campos extra; 422 sin efectos.
    as_user(client, make_user(db))
    before = _counts(db)
    assert client.post(ME_COMPANIES, json=body).status_code == 422
    assert _counts(db) == before


def test_empresa_creada_solo_la_ve_su_creador(client, db):
    # R-EMP-06 (#495) (aislamiento) y R-ACC-81: solo el creador ve la empresa en su selector; un ajeno recibe 403.
    creator = make_user(db)
    ajeno = make_user(db)
    as_user(client, creator)
    cid = _create(client).json()["id"]

    assert cid in [c["id"] for c in client.get(ME_COMPANIES).json()]
    # R-ACC-38: switch-scope con la empresa creada responde 200.
    assert client.post(SWITCH_SCOPE, json={"company_id": cid}).status_code == 200

    as_user(client, ajeno)
    assert cid not in [c["id"] for c in client.get(ME_COMPANIES).json()]
    assert client.get(f"{COMPANIES}/{cid}").status_code == 403


# --- B. PUT /v2/companies/{id}/name: renombrado del worker unico ---


def test_worker_unico_renombra_la_empresa_y_audita(client, db, worker_unico):
    # R-EMP-07 (#495) (renombrado): el worker unico de una autonoma activa cambia el nombre (recortado) y queda auditado.
    company = worker_unico.company
    old_name = company.name
    as_user(client, worker_unico.user, company)

    resp = _rename(client, company.id, "  Escuela Sierra Nueva  ")

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"id": str(company.id), "name": "Escuela Sierra Nueva"}
    assert _company_row(db, company.id).name == "Escuela Sierra Nueva"
    rows = _rows(db, AuditAction.COMPANY_UPDATED, company_id=company.id)
    assert len(rows) == 1
    assert rows[0].actor_user_id == worker_unico.user.id
    assert rows[0].old_value == {"name": old_name}
    assert rows[0].new_value == {"name": "Escuela Sierra Nueva"}


def test_mismo_nombre_responde_200_sin_auditoria(client, db, worker_unico):
    # R-EMP-07 (#495): sin cambio real la respuesta es 200 y no se audita.
    company = worker_unico.company
    as_user(client, worker_unico.user, company)
    resp = _rename(client, company.id, company.name)
    assert resp.status_code == 200, resp.text
    assert _rows(db, AuditAction.COMPANY_UPDATED, company_id=company.id) == []


def test_miembro_inactivo_adicional_no_impide_renombrar(client, db, worker_unico):
    # R-EMP-07 (#495): solo cuentan los miembros activos; una membresia inactiva ajena no bloquea al worker.
    company = worker_unico.company
    make_member(db, make_user(db), company, role="worker", is_active=False)
    as_user(client, worker_unico.user, company)
    assert _rename(client, company.id, "Sin bloqueo").status_code == 200


def _manager_autonoma(db):
    user = make_user(db)
    company = _own(db, user, role="manager")
    return user, company, company, {}


def _manager_gestionada(db):
    user = make_user(db)
    company = _own(db, user, is_managed=True, role="manager")
    return user, company, company, {}


def _worker_gestionada(db):
    user = make_user(db)
    company = _own(db, user, is_managed=True)
    return user, company, company, {}


def _worker_compartida(db):
    user = make_user(db)
    company = _own(db, user, others=True)
    return user, company, company, {}


def _ajeno(db):
    company = _own(db, make_user(db))
    return make_user(db), company, company, {}


def _otra_empresa_activa(db):
    user = make_user(db)
    company = _own(db, user)
    other = _own(db, user)
    return user, company, other, {}


def _suspendida(db):
    user = make_user(db)
    company = _own(db, user, is_active=False)
    return user, company, company, {}


def _ver_como(db):
    company = _own(db, make_user(db))
    return make_user(db, role="admin"), company, company, {"claims": {"view_as": "manager"}}


def _suplantacion_renombrado(db):
    user = make_user(db)
    company = _own(db, user)
    pa = make_user(db, role="admin")
    return user, company, company, {"scope": "impersonated", "claims": {"admin_user_id": str(pa.id)}}


CASOS_403 = {
    "manager_autonoma": _manager_autonoma,
    "manager_gestionada": _manager_gestionada,
    "worker_gestionada": _worker_gestionada,
    "worker_autonoma_compartida": _worker_compartida,
    "usuario_ajeno": _ajeno,
    "token_otra_empresa": _otra_empresa_activa,
    "empresa_suspendida": _suspendida,
    "ver_como": _ver_como,
    "suplantacion": _suplantacion_renombrado,
}


@pytest.mark.parametrize("caso", list(CASOS_403))
def test_renombrado_denegado_no_cambia_nada(client, db, caso):
    # R-EMP-07 (#495): solo el worker unico de una autonoma activa renombra; el resto recibe 403 sin cambios ni auditoria.
    user, company, token_company, kwargs = CASOS_403[caso](db)
    as_user(client, user, token_company, **kwargs)
    before = company.name
    assert _rename(client, company.id, "Nombre nuevo").status_code == 403
    assert _company_row(db, company.id).name == before
    assert _rows(db, AuditAction.COMPANY_UPDATED, company_id=company.id) == []


def test_token_de_otra_empresa_indica_cambia_a_esta_empresa(client, db):
    # R-EMP-07 (#495): el worker con el token en otra empresa activa recibe el mensaje de cambio de empresa.
    user, company, token_company, _ = _otra_empresa_activa(db)
    as_user(client, user, token_company)
    resp = _rename(client, company.id, "Nombre nuevo")
    assert resp.status_code == 403
    assert resp.json()["detail"] == MSG_SWITCH_COMPANY


def test_pa_renombra_empresas_gestionadas_y_compartidas(client, db):
    # R-EMP-07 (#495): el PA renombra cualquier empresa; queda auditado con su id como actor.
    pa = make_user(db, role="admin")
    gestionada = make_company(db, is_managed=True)
    compartida = _own(db, make_user(db), others=True)
    for company in (gestionada, compartida):
        as_user(client, pa, company)
        resp = _rename(client, company.id, "Renombrada")
        assert resp.status_code == 200, resp.text
        assert resp.json() == {"id": str(company.id), "name": "Renombrada"}
        rows = _rows(db, AuditAction.COMPANY_UPDATED, company_id=company.id)
        assert len(rows) == 1
        assert rows[0].actor_user_id == pa.id


def test_pa_empresa_inexistente_responde_404(client, db):
    # R-EMP-07 (#495): el PA recibe 404 si la empresa no existe (mensaje de authorize_company).
    as_user(client, make_user(db, role="admin"))
    resp = _rename(client, uuid.uuid4(), "Nombre")
    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == "Empresa no encontrada"


@pytest.mark.parametrize(
    "body",
    [{"name": None}, {"name": ""}, {"name": "   "}, {"name": "x" * 121}, {"name": "Ok", "is_managed": True}],
    ids=["null", "vacio", "espacios", "121_caracteres", "campo_extra"],
)
def test_renombrado_valida_el_cuerpo(client, db, worker_unico, body):
    # R-EMP-07 (#495): nombre de 1 a 120 caracteres tras recortar y sin campos extra; 422 sin cambios.
    company = worker_unico.company
    as_user(client, worker_unico.user, company)
    before = company.name
    assert client.put(f"{COMPANIES}/{company.id}/name", json=body).status_code == 422
    assert _company_row(db, company.id).name == before


def test_worker_sigue_sin_edicion_completa_ni_alta_de_empresas(client, db, worker_unico):
    # R-EMP-07 (#495): el renombrado no abre PUT /v2/companies/{id} ni POST /v2/companies al worker.
    company = worker_unico.company
    as_user(client, worker_unico.user, company)
    body = {"name": "Otro nombre", "tax_config": {}}
    assert client.put(f"{COMPANIES}/{company.id}", json=body).status_code == 403
    assert client.post(COMPANIES, json=body).status_code == 403


# --- C. Caracteres de control Cc en el nombre (#534) ---

CONTROL_EN_NOMBRE = [
    "Escuela\x00Sierra",
    "Escuela\nSierra",
    "Escuela\x1bSierra",
    "\x7fEscuela",
    "Escuela\x00",
]
CONTROL_IDS = ["nul_medio", "lf_medio", "esc_medio", "del_inicio", "nul_final"]


@pytest.mark.parametrize("name", CONTROL_EN_NOMBRE, ids=CONTROL_IDS)
def test_alta_propia_rechaza_caracteres_de_control(client, db, name):
    # R-EMP-01 y R-EMP-06 (#534): un caracter Cc en el nombre da 422 sin efectos (ni empresa, ni membresia, ni auditoria).
    as_user(client, make_user(db))
    before = _counts(db)
    assert _create(client, name=name).status_code == 422
    assert _counts(db) == before


@pytest.mark.parametrize("name", CONTROL_EN_NOMBRE, ids=CONTROL_IDS)
def test_renombrado_rechaza_caracteres_de_control(client, db, worker_unico, name):
    # R-EMP-01 y R-EMP-07 (#534): un caracter Cc en el nombre da 422 sin cambiar el nombre ni auditar.
    company = worker_unico.company
    as_user(client, worker_unico.user, company)
    before = company.name
    assert _rename(client, company.id, name).status_code == 422
    assert _company_row(db, company.id).name == before
    assert _rows(db, AuditAction.COMPANY_UPDATED, company_id=company.id) == []
