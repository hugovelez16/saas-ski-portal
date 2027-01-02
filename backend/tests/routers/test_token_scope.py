"""
Pruebas del contrato de token minimo, seleccion de empresa y retirada del modo "ver como" (PR-04.0, #490).

Describen el contrato nuevo: el JWT solo lleva sub, cid, scope, exp, iat, type y jti; el rol
se consulta en BD; switch-scope, login, verify-2fa y refresh aplican las mismas reglas de
resolucion de empresa activa. switch-scope ya no acepta view_as (422) y los tokens heredados
con view_as se tratan como contexto neutro o renovable sin esa clave (#490).
"""

import secrets
import uuid
from datetime import datetime

import auth
import pyotp
import pytest

from tests.factories import as_user, make_company, make_member, with_refresh_session
from tests.factories import make_user as _make_user

PASSWORD = secrets.token_urlsafe()
BASE_CLAIMS = {"sub", "cid", "scope", "exp", "iat", "type", "jti"}
MSG_NO_ACCESS = "No tienes acceso a esta empresa"
MSG_SUSPENDED = "Empresa inactiva o suspendida"


def make_user(db, **kwargs):
    kwargs.setdefault("password", PASSWORD)
    return _make_user(db, **kwargs)


# --- Helpers ---


def _cookie(resp, name):
    """Valor de una cookie emitida por la respuesta. El cliente de pruebas no reenvia cookies `secure` por HTTP."""
    for raw in resp.headers.get_list("set-cookie"):
        key, _, value = raw.split(";", 1)[0].partition("=")
        if key.strip() == name:
            return value
    return None


def _decode(token):
    return auth.jwt.decode(token, auth.PUBLIC_KEY, algorithms=["RS256"])


def _use_token(client, token):
    client.cookies.clear()
    client.cookies.set("access_token", token)


def _current_access(client):
    """Access token que el cliente envia en la siguiente peticion."""
    return client.cookies.get("access_token")


def _use_refresh(client, token):
    client.cookies.clear()
    client.cookies.set("refresh_token", token)


def _login(client, user, company_id=None):
    """POST /v2/auth/token (form). Deja el access token en el cliente. Devuelve (access, refresh)."""
    client.cookies.clear()
    data = {"username": user.email, "password": PASSWORD}
    if company_id is not None:
        data["company_id"] = str(company_id)
    resp = client.post("/v2/auth/token", data=data)
    assert resp.status_code == 200, resp.text
    access = _cookie(resp, "access_token")
    refresh = _cookie(resp, "refresh_token")
    _use_token(client, access)
    return access, refresh


def _me(client):
    resp = client.get("/v2/me")
    assert resp.status_code == 200, resp.text
    return resp.json()


def _join(db, user, sort_order=1000, *, active=True, company_active=True, role="worker", joined_at=None):
    """Crea una empresa y una membresia del usuario. Devuelve (empresa, membresia)."""
    company = make_company(db, is_active=company_active)
    member = make_member(db, user, company, role=role, is_active=active)
    member.sort_order = sort_order
    if joined_at is not None:
        member.joined_at = joined_at
    db.commit()
    db.refresh(member)
    return company, member


def _user_2fa(db, **kwargs):
    secret = pyotp.random_base32()
    user = make_user(db, **kwargs)
    user.is_2fa_enabled = True
    user.otp_secret = auth.encrypt_secret(secret)
    db.commit()
    db.refresh(user)
    return user, secret


def _verify_2fa(client, provisional, body):
    _use_token(client, provisional)
    return client.post("/v2/auth/verify-2fa", json=body)


def _assert_cid(payload, expected_company_id):
    if expected_company_id is None:
        assert "cid" not in payload, payload
    else:
        assert payload.get("cid") == str(expected_company_id), payload


def _work_log_body(user, company):
    return {
        "type": "particular",
        "start_date": "2026-01-10",
        "end_date": "2026-01-10",
        "start_time": "09:00:00",
        "end_time": "11:00:00",
        "net_amount": 40.0,
        "user_id": str(user.id),
        "company_id": str(company.id),
    }


# --- Casos de seleccion de empresa (login y verify-2fa comparten las mismas reglas) ---
# Cada builder recibe (db, user) y devuelve (company_id pedido por el cliente, company_id esperado).


def _case_requested_active_membership(db, user):
    a, _ = _join(db, user, 2)
    _join(db, user, 1)
    return a.id, a.id


def _case_requested_without_membership(db, user):
    b, _ = _join(db, user, 1)
    other = make_company(db)
    return other.id, b.id


def _case_requested_inactive_membership(db, user):
    a, _ = _join(db, user, 1, active=False)
    b, _ = _join(db, user, 2)
    return a.id, b.id


def _case_requested_nonexistent(db, user):
    a, _ = _join(db, user, 1)
    _join(db, user, 2)
    return uuid.uuid4(), a.id


def _case_requested_suspended_company(db, user):
    a, _ = _join(db, user, 1, company_active=False)
    b, _ = _join(db, user, 2)
    return a.id, b.id


def _case_no_request_uses_sort_order(db, user):
    _join(db, user, 2)
    b, _ = _join(db, user, 1)
    return None, b.id


def _case_no_request_skips_suspended(db, user):
    _join(db, user, 1, company_active=False)
    b, _ = _join(db, user, 2)
    return None, b.id


SELECTION_CASES = [
    pytest.param(_case_requested_active_membership, id="company_id_membresia_activa"),
    pytest.param(_case_requested_without_membership, id="company_id_sin_membresia"),
    pytest.param(_case_requested_inactive_membership, id="company_id_membresia_inactiva"),
    pytest.param(_case_requested_nonexistent, id="company_id_inexistente"),
    pytest.param(_case_requested_suspended_company, id="company_id_empresa_suspendida"),
    pytest.param(_case_no_request_uses_sort_order, id="sin_company_id_sort_order"),
    pytest.param(_case_no_request_skips_suspended, id="sin_company_id_salta_suspendida"),
]


# --- 1. Claims minimos ---


def test_access_token_claims_are_minimal(client, db):
    manager = make_user(db)
    company = make_company(db)
    make_member(db, manager, company, role="manager")

    access, _ = _login(client, manager)

    payload = _decode(access)
    assert set(payload) == BASE_CLAIMS
    assert payload["cid"] == str(company.id)


def test_platform_admin_token_without_company_has_no_cid(client, db):
    """R-ACC-37: el PA inicia sesion siempre sin cid."""
    pa = make_user(db, role="admin")

    access, _ = _login(client, pa)

    payload = _decode(access)
    assert "cid" not in payload
    assert set(payload) == BASE_CLAIMS - {"cid"}


# --- 2. switch-scope ignora el rol enviado por el cliente ---


@pytest.mark.parametrize(
    "member_role, client_role, expected_role",
    [
        ("worker", "manager", "worker"),
        ("manager", "worker", "manager"),
    ],
)
def test_switch_scope_rejects_client_role(client, db, member_role, client_role, expected_role):
    """R-ACC-38: switch-scope nunca acepta el rol enviado por el cliente: campo extra -> 422 sin tokens nuevos."""
    user = make_user(db)
    company = make_company(db)
    make_member(db, user, company, role=member_role)
    _login(client, user)

    resp = client.post(
        "/v2/auth/switch-scope",
        json={"company_id": str(company.id), "company_role": client_role},
    )

    assert resp.status_code == 422, resp.text
    assert "access_token" not in resp.cookies
    assert _me(client)["active_role"] == expected_role


# --- 3. switch-scope exige membresia activa y empresa activa ---


@pytest.mark.parametrize("role", ["worker", "manager"])
@pytest.mark.parametrize(
    "scenario, expected_detail",
    [
        ("sin_membresia", MSG_NO_ACCESS),
        ("membresia_inactiva", MSG_NO_ACCESS),
        ("empresa_suspendida", MSG_SUSPENDED),
        ("empresa_inexistente", MSG_NO_ACCESS),
    ],
)
def test_switch_scope_requires_active_membership(client, db, role, scenario, expected_detail):
    """R-ACC-39, R-ACC-61: switch-scope de un no PA rechaza sin membresia, inactiva, inexistente y suspendida."""
    user = make_user(db)
    home, _ = _join(db, user, 1, role=role)
    _login(client, user)
    assert _decode(_current_access(client))["cid"] == str(home.id)

    if scenario == "sin_membresia":
        target = make_company(db)
    elif scenario == "membresia_inactiva":
        target = make_company(db)
        make_member(db, user, target, role=role, is_active=False)
    elif scenario == "empresa_suspendida":
        target, _ = _join(db, user, 2, company_active=False, role=role)
    else:
        target = None
    target_id = target.id if target is not None else uuid.uuid4()

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(target_id)})

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == expected_detail


# --- 4. switch-scope para platform admin ---


def test_switch_scope_platform_admin_without_company_resets_context(client, db):
    """R-ACC-37: switch-scope sin company_id deja al PA en contexto neutro sin cid."""
    pa = make_user(db, role="admin")
    _login(client, pa)
    with_refresh_session(client, db, pa)

    resp = client.post("/v2/auth/switch-scope", json={})

    assert resp.status_code == 200, resp.text
    _use_token(client, _cookie(resp, "access_token"))
    assert "cid" not in _decode(_current_access(client))
    assert _me(client)["active_company_id"] is None


def test_switch_scope_platform_admin_active_company(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    _login(client, pa)
    with_refresh_session(client, db, pa)

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(company.id)})

    assert resp.status_code == 200, resp.text
    _use_token(client, _cookie(resp, "access_token"))
    payload = _decode(_current_access(client))
    assert payload["cid"] == str(company.id)
    assert "view_as" not in payload
    assert _me(client)["active_role"] is None


def test_switch_scope_platform_admin_suspended_company_is_allowed(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db, is_active=False)
    _login(client, pa)
    with_refresh_session(client, db, pa)

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(company.id)})

    assert resp.status_code == 200, resp.text
    _use_token(client, _cookie(resp, "access_token"))
    assert _decode(_current_access(client))["cid"] == str(company.id)


def test_switch_scope_platform_admin_nonexistent_company_returns_404(client, db):
    """R-ACC-40 (parte vigente: empresa inexistente 404 para el PA), R-ACC-61."""
    pa = make_user(db, role="admin")
    _login(client, pa)

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(uuid.uuid4())})

    assert resp.status_code == 404, resp.text


# --- 5. Retirada de "ver como" (#490) ---


@pytest.mark.parametrize("role", ["pa", "manager"])
@pytest.mark.parametrize(
    "payload_builder",
    [
        pytest.param(lambda company_id: {"company_id": company_id, "view_as": "worker"}, id="view_as_worker"),
        pytest.param(lambda company_id: {"company_id": company_id, "view_as": "manager"}, id="view_as_manager"),
        pytest.param(lambda company_id: {"company_id": company_id, "view_as": None}, id="view_as_null_con_company_id"),
        pytest.param(lambda company_id: {"view_as": None}, id="view_as_null_sin_company_id"),
        pytest.param(lambda company_id: {"view_as": "worker"}, id="view_as_sin_company_id"),
    ],
)
def test_switch_scope_rejects_view_as_field(client, db, role, payload_builder):
    """#490: el campo view_as se retira de switch-scope; cualquier valor responde 422 para el PA y para un manager,
    y no se emite access_token."""
    if role == "pa":
        user = make_user(db, role="admin")
        company = make_company(db)
    else:
        user = make_user(db)
        company, _ = _join(db, user, 1, role="manager")
    _login(client, user)

    resp = client.post("/v2/auth/switch-scope", json=payload_builder(str(company.id)))

    assert resp.status_code == 422, resp.text
    assert _cookie(resp, "access_token") is None


# #490: switch-scope del PA sin view_as emite access y refresh sin la clave view_as.
def test_switch_scope_pa_without_view_as_emits_tokens_without_view_as_claim(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    _login(client, pa)
    with_refresh_session(client, db, pa)

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(company.id)})

    assert resp.status_code == 200, resp.text
    access = _decode(_cookie(resp, "access_token"))
    refresh = _decode(_cookie(resp, "refresh_token"))
    assert access["cid"] == str(company.id)
    assert "view_as" not in access
    assert "view_as" not in refresh


# #490: un access token de PA heredado con view_as="worker" se trata como contexto neutro sin modo solo lectura.
def test_legacy_access_token_with_view_as_claim_is_ignored(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    as_user(client, pa, company, claims={"is_admin": True, "view_as": "worker"})

    me = _me(client)

    assert me["active_role"] is None
    assert me["is_read_only_view"] is False
    assert "view_as" not in me
    resp = client.get("/v2/admin/users")
    assert resp.status_code == 200, resp.text


# #490: un refresh heredado de PA con cid y view_as se renueva sin view_as y conserva cid.
def test_legacy_refresh_token_with_view_as_claim_is_renewed_without_it(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    refresh = auth.create_refresh_token(
        {"sub": str(pa.id), "scope": "full", "cid": str(company.id), "view_as": "worker"}
    )
    auth.create_session(db, str(pa.id), refresh)

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    access = _decode(_cookie(resp, "access_token"))
    new_refresh = _cookie(resp, "refresh_token")
    assert new_refresh is not None, "refresh-token debe emitir un refresh_token nuevo"
    new_refresh_payload = _decode(new_refresh)
    _assert_cid(access, company.id)
    _assert_cid(new_refresh_payload, company.id)
    assert "view_as" not in access
    assert "view_as" not in new_refresh_payload


# --- 6. Seleccion de empresa en login ---


@pytest.mark.parametrize("build", SELECTION_CASES)
def test_login_company_selection(client, db, build):
    """R-ACC-34: en login, company_id es una sugerencia valida solo con membresia y empresa activas."""
    user = make_user(db)
    requested, expected = build(db, user)

    access, _ = _login(client, user, company_id=requested)

    _assert_cid(_decode(access), expected)


def test_login_fallback_breaks_ties_by_joined_at(client, db):
    user = make_user(db)
    _join(db, user, 1000, joined_at=datetime(2026, 3, 1))
    early, _ = _join(db, user, 1000, joined_at=datetime(2025, 1, 1))

    access, _ = _login(client, user)

    _assert_cid(_decode(access), early.id)


def test_login_user_with_only_suspended_companies_has_no_cid(client, db):
    """R-ACC-35: sin empresa activa, el token de login no lleva cid."""
    user = make_user(db)
    _join(db, user, 1, company_active=False)

    access, _ = _login(client, user)

    _assert_cid(_decode(access), None)


def test_login_user_without_memberships_has_no_cid_and_me_is_ok(client, db):
    """R-ACC-35: un usuario sin membresias inicia sesion sin cid."""
    user = make_user(db)

    access, _ = _login(client, user)

    _assert_cid(_decode(access), None)
    assert _me(client)["active_company_id"] is None


@pytest.mark.parametrize("with_company_id", [False, True], ids=["sin_company_id", "con_company_id"])
def test_platform_admin_login_has_no_cid(client, db, with_company_id):
    """R-ACC-37: el PA inicia sesion siempre sin cid aunque envie company_id."""
    pa = make_user(db, role="admin")
    company, _ = _join(db, pa, 1)

    access, _ = _login(client, pa, company_id=company.id if with_company_id else None)

    _assert_cid(_decode(access), None)


# --- 6b. Seleccion de empresa en verify-2fa ---


@pytest.mark.parametrize("build", SELECTION_CASES)
def test_verify_2fa_company_selection(client, db, build):
    """R-ACC-34: en verify-2fa, company_id aplica las mismas reglas que en login."""
    user, secret = _user_2fa(db)
    requested, expected = build(db, user)
    provisional, _ = _login(client, user)
    _assert_cid(_decode(provisional), None)
    assert _decode(provisional)["scope"] == "2fa_pending"

    body = {"code": pyotp.TOTP(secret).now()}
    if requested is not None:
        body["company_id"] = str(requested)
    resp = _verify_2fa(client, provisional, body)

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), expected)


def test_verify_2fa_user_without_memberships_has_no_cid(client, db):
    user, secret = _user_2fa(db)
    provisional, _ = _login(client, user)

    resp = _verify_2fa(client, provisional, {"code": pyotp.TOTP(secret).now()})

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), None)


def test_verify_2fa_platform_admin_with_company_id_has_no_cid(client, db):
    """R-ACC-37: en verify-2fa, el PA tampoco recibe cid aunque envie company_id."""
    pa, secret = _user_2fa(db, role="admin")
    company, _ = _join(db, pa, 1)
    provisional, _ = _login(client, pa, company_id=company.id)

    resp = _verify_2fa(client, provisional, {"code": pyotp.TOTP(secret).now(), "company_id": str(company.id)})

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), None)


def test_verify_2fa_malformed_company_id_returns_422(client, db):
    user, secret = _user_2fa(db)
    provisional, _ = _login(client, user)

    resp = _verify_2fa(client, provisional, {"code": pyotp.TOTP(secret).now(), "company_id": "no-es-uuid"})

    assert resp.status_code == 422, resp.text


def test_verify_2fa_wrong_code_returns_400(client, db):
    user, _ = _user_2fa(db)
    provisional, _ = _login(client, user)

    resp = _verify_2fa(client, provisional, {"code": "000000"})

    assert resp.status_code == 400, resp.text


def test_verify_2fa_rejects_token_that_is_not_pending(client, db):
    user, secret = _user_2fa(db)
    company, _ = _join(db, user, 1)
    as_user(client, user, company)

    resp = client.post("/v2/auth/verify-2fa", json={"code": pyotp.TOTP(secret).now()})

    assert resp.status_code == 403, resp.text


def test_2fa_login_never_sends_cid_even_with_company_id(client, db):
    user, _ = _user_2fa(db)
    company, _ = _join(db, user, 1)

    provisional, _ = _login(client, user, company_id=company.id)

    payload = _decode(provisional)
    assert "cid" not in payload
    assert payload["scope"] == "2fa_pending"


# --- 7. refresh aplica las mismas reglas ---


@pytest.mark.parametrize(
    "scenario, expects_b",
    [
        ("membresia_a_revocada", True),
        ("empresa_a_suspendida", True),
        ("empresa_a_y_b_suspendidas", False),
    ],
)
def test_refresh_applies_same_rules(client, db, scenario, expects_b):
    user = make_user(db)
    a, a_member = _join(db, user, 1)
    b, _ = _join(db, user, 2)
    access, refresh = _login(client, user)
    _assert_cid(_decode(access), a.id)

    if scenario == "membresia_a_revocada":
        a_member.is_active = False
    elif scenario == "empresa_a_suspendida":
        a.is_active = False
    else:
        a.is_active = False
        b.is_active = False
    db.commit()

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), b.id if expects_b else None)


# --- 8. cid nunca sin rol de empresa ---


def _scenario_worker(db):
    user = make_user(db)
    _join(db, user, 1, role="worker")
    return user


def _scenario_manager(db):
    user = make_user(db)
    _join(db, user, 1, role="manager")
    return user


def _scenario_only_suspended(db):
    user = make_user(db)
    _join(db, user, 1, company_active=False)
    return user


def _scenario_only_inactive_membership(db):
    user = make_user(db)
    _join(db, user, 1, active=False)
    return user


def _scenario_no_memberships(db):
    return make_user(db)


def _scenario_platform_admin(db):
    return make_user(db, role="admin")


@pytest.mark.parametrize(
    "scenario",
    [
        _scenario_worker,
        _scenario_manager,
        _scenario_only_suspended,
        _scenario_only_inactive_membership,
        _scenario_no_memberships,
        _scenario_platform_admin,
    ],
    ids=lambda f: f.__name__,
)
def test_cid_never_without_role(client, db, scenario):
    user = scenario(db)
    access, _ = _login(client, user)

    payload = _decode(access)
    me = _me(client)

    assert (payload.get("cid") is None) == (me["active_company_id"] is None)
    if me["active_role"] is not None:
        assert me["active_company_id"] is not None
    if not me["is_platform_admin"]:
        assert me["active_company_id"] is None or me["active_role"] in ("worker", "manager")


# --- 9. Token de impersonacion ---


def test_impersonation_token(client, db):
    """R-ACC-51: el token de suplantacion lleva scope=impersonated, admin_user_id y exp a 10 min."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    _join(db, target, 1)
    as_user(client, pa)

    resp = client.post(f"/v2/admin/impersonate/{target.id}")

    assert resp.status_code == 200, resp.text
    payload = _decode(_cookie(resp, "access_token"))
    assert payload["scope"] == "impersonated"
    assert payload["admin_user_id"] == str(pa.id)
    assert 9 * 60 <= payload["exp"] - payload["iat"] <= 11 * 60
    assert set(payload) <= BASE_CLAIMS | {"admin_user_id"}
    _use_token(client, _cookie(resp, "access_token"))
    me = _me(client)
    assert me["is_impersonated"] is True
    assert me["is_platform_admin"] is False


def test_switch_scope_allowed_while_impersonating_preserves_readonly_and_exp(client, db):
    """R-ACC-42 / R-ACC-66: durante suplantacion, switch-scope cambia entre empresas activas
    del suplantado manteniendo scope=impersonated, admin_user_id, solo lectura y la exp original."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    company_a, _ = _join(db, target, 1, role="worker")
    company_b, _ = _join(db, target, 2, role="manager")
    as_user(client, pa)
    resp = client.post(f"/v2/admin/impersonate/{target.id}")
    assert resp.status_code == 200, resp.text
    initial_payload = _decode(_cookie(resp, "access_token"))
    assert initial_payload["cid"] == str(company_a.id)
    _use_token(client, _cookie(resp, "access_token"))
    client.cookies.set("refresh_token", _cookie(resp, "refresh_token"))

    switch_resp = client.post("/v2/auth/switch-scope", json={"company_id": str(company_b.id)})

    assert switch_resp.status_code == 200, switch_resp.text
    switched_access = _cookie(switch_resp, "access_token")
    switched_refresh = _cookie(switch_resp, "refresh_token")
    switched_payload = _decode(switched_access)
    assert switched_payload["scope"] == "impersonated"
    assert switched_payload["admin_user_id"] == str(pa.id)
    assert switched_payload["sub"] == str(target.id)
    assert switched_payload["cid"] == str(company_b.id)
    assert switched_payload["exp"] == initial_payload["exp"]

    _use_token(client, switched_access)
    me = _me(client)
    assert me["active_company_id"] == str(company_b.id)
    assert me["active_role"] == "manager"
    assert me["is_impersonated"] is True
    assert me["is_read_only_view"] is True

    # Solo lectura durante suplantacion (R-ACC-66)
    write_resp = client.post("/v2/work-logs", json=_work_log_body(target, company_b))
    assert write_resp.status_code == 403, write_resp.text

    # No se puede renovar el refresh tras cambiar de empresa
    _use_refresh(client, switched_refresh)
    assert client.post("/v2/auth/refresh-token").status_code == 401


@pytest.mark.parametrize(
    "scenario, expected_status, expected_detail",
    [
        ("sin_company_id", 400, "company_id is required"),
        ("sin_membresia", 403, MSG_NO_ACCESS),
        ("membresia_inactiva", 403, MSG_NO_ACCESS),
        ("empresa_suspendida", 403, MSG_SUSPENDED),
        ("empresa_inexistente", 403, MSG_NO_ACCESS),
    ],
)
def test_switch_scope_while_impersonating_rejects_invalid_targets(
    client, db, scenario, expected_status, expected_detail
):
    """R-ACC-39, R-ACC-42, R-ACC-61: durante suplantacion, switch-scope rechaza destinos sin membresia o suspendidos."""
    pa = make_user(db, role="admin")
    target = make_user(db)
    home, _ = _join(db, target, 1)
    as_user(client, pa)
    imp = client.post(f"/v2/admin/impersonate/{target.id}")
    assert imp.status_code == 200, imp.text
    _use_token(client, _cookie(imp, "access_token"))

    if scenario == "sin_company_id":
        body = {}
    elif scenario == "sin_membresia":
        body = {"company_id": str(make_company(db).id)}
    elif scenario == "membresia_inactiva":
        inactive = make_company(db)
        make_member(db, target, inactive, is_active=False)
        body = {"company_id": str(inactive.id)}
    elif scenario == "empresa_suspendida":
        suspended, _ = _join(db, target, 2, company_active=False)
        body = {"company_id": str(suspended.id)}
    else:
        body = {"company_id": str(uuid.uuid4())}

    resp = client.post("/v2/auth/switch-scope", json=body)

    assert resp.status_code == expected_status, resp.text
    assert resp.json()["detail"] == expected_detail


# #490: durante suplantacion, switch-scope con view_as responde 422 y no emite access_token.
def test_switch_scope_while_impersonating_rejects_view_as_field(client, db):
    pa = make_user(db, role="admin")
    target = make_user(db)
    home, _ = _join(db, target, 1)
    as_user(client, pa)
    imp = client.post(f"/v2/admin/impersonate/{target.id}")
    assert imp.status_code == 200, imp.text
    _use_token(client, _cookie(imp, "access_token"))

    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(home.id), "view_as": "worker"})

    assert resp.status_code == 422, resp.text
    assert _cookie(resp, "access_token") is None


# --- 10. refresh conserva el contexto de la sesion ---


# Issue #79, seccion 9: una sesion impersonada no se puede refrescar.
def test_impersonated_session_cannot_refresh(client, db):
    pa = make_user(db, role="admin")
    target = make_user(db)
    _join(db, target, 1)
    as_user(client, pa)
    resp = client.post(f"/v2/admin/impersonate/{target.id}")
    assert resp.status_code == 200, resp.text
    refresh = _cookie(resp, "refresh_token")
    assert refresh is not None, "impersonate debe emitir refresh_token"

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 401, resp.text
    assert _cookie(resp, "access_token") is None


# Issue #79, seccion 10 caso 2: el refresh de switch-scope conserva la empresa B elegida.
def test_refresh_after_switch_scope_keeps_target_company(client, db):
    user = make_user(db)
    _join(db, user, 1)
    b, _ = _join(db, user, 2)
    _login(client, user)
    with_refresh_session(client, db, user)
    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(b.id)})
    assert resp.status_code == 200, resp.text
    refresh = _cookie(resp, "refresh_token")
    assert refresh is not None, "switch-scope debe emitir refresh_token"

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), b.id)


# Issue #79, seccion 10 caso 3: si la membresia de B se revoca, el refresh aplica resolve_active_company y cae en A.
def test_refresh_after_switch_scope_falls_back_when_target_revoked(client, db):
    user = make_user(db)
    a, _ = _join(db, user, 1)
    b, b_member = _join(db, user, 2)
    _login(client, user)
    with_refresh_session(client, db, user)
    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(b.id)})
    assert resp.status_code == 200, resp.text
    refresh = _cookie(resp, "refresh_token")
    assert refresh is not None, "switch-scope debe emitir refresh_token"
    b_member.is_active = False
    db.commit()

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), a.id)


# Issue #79, seccion 10 caso 5: tras switch-scope a contexto neutro el refresh no reintroduce cid.
def test_refresh_after_neutral_switch_scope_has_no_cid(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db)
    _login(client, pa)
    with_refresh_session(client, db, pa)
    resp = client.post("/v2/auth/switch-scope", json={"company_id": str(company.id)})
    assert resp.status_code == 200, resp.text
    _use_token(client, _cookie(resp, "access_token"))
    with_refresh_session(client, db, pa)

    resp = client.post("/v2/auth/switch-scope", json={})
    assert resp.status_code == 200, resp.text
    refresh = _cookie(resp, "refresh_token")
    assert refresh is not None, "switch-scope debe emitir refresh_token"

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), None)


# Issue #109: el refresh de un PA con cid de empresa inexistente vuelve a contexto neutro sin view_as.
def test_refresh_platform_admin_with_deleted_company_drops_cid_and_view_as(client, db):
    pa = make_user(db, role="admin")
    missing_cid = str(uuid.uuid4())
    refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full", "cid": missing_cid, "view_as": "worker"})
    auth.create_session(db, str(pa.id), refresh)

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    payload = _decode(_cookie(resp, "access_token"))
    _assert_cid(payload, None)
    assert "view_as" not in payload


# Issue #109: el refresh de un PA con cid de empresa existente (incluso suspendida) conserva cid.
def test_refresh_platform_admin_with_suspended_company_keeps_cid(client, db):
    pa = make_user(db, role="admin")
    company = make_company(db, is_active=False)
    refresh = auth.create_refresh_token({"sub": str(pa.id), "scope": "full", "cid": str(company.id)})
    auth.create_session(db, str(pa.id), refresh)

    _use_refresh(client, refresh)
    resp = client.post("/v2/auth/refresh-token")

    assert resp.status_code == 200, resp.text
    _assert_cid(_decode(_cookie(resp, "access_token")), company.id)
