"""Surrogates Unicode sueltos en los campos de texto libre de entrada de la API v2 (#722).

Un escape JSON como "\\ud800" es un surrogate suelto: Python lo acepta en str, pero no se puede
codificar a UTF-8. Cualquier campo de entrada que lo reciba debe responder 422 (no 500), con un `loc`
que contenga el nombre del campo, y sin efectos en la base de datos. Los emojis (incluidas las
secuencias con U+200D) y los pares surrogate validos se siguen aceptando.

El cuerpo se envia como bytes crudos con json.dumps(ensure_ascii), igual que en
test_company_name_surrogates.py. En los casos validos, los emojis viajan como pares surrogate escapados.

El nombre de empresa ya esta cubierto en test_company_name_surrogates.py (#658).
"""

import json
import secrets
import uuid
from types import SimpleNamespace

import auth
import main
import models
import pyotp
import pytest
from database import Base
from routers.v2 import deps as v2_deps
from sqlalchemy import select

from tests.factories import as_user, make_company, make_member, make_user, make_work_log
from tests.routers.v2.test_v2_assistant import FakeAssistant

SUR = "ab\ud800cd"
# Acento, emoji compuesto con U+200D (categoria Cf): texto valido.
OK = "Pe\u00f1a \U0001f468\u200d\U0001f3eb"

JSON_HEADERS = {"Content-Type": "application/json"}


# --- Preparacion de actores y datos ---


def _anon(client, db):
    client.cookies.clear()
    return SimpleNamespace()


def _user(client, db):
    user = make_user(db)
    as_user(client, user)
    return SimpleNamespace(user=user)


def _assistant_user(client, db):
    """Usuario con el asistente sustituido: sin proveedor configurado el endpoint responde 503."""
    main.app.dependency_overrides[v2_deps.get_assistant] = FakeAssistant
    return _user(client, db)


def _pa(client, db):
    pa = make_user(db, role="admin")
    as_user(client, pa)
    return SimpleNamespace(user=pa, target=make_user(db), company=make_company(db, is_managed=True))


def _manager(client, db):
    """Manager autenticado de una empresa gestionada con un worker."""
    company = make_company(db, is_managed=True)
    manager, worker = make_user(db), make_user(db)
    make_member(db, manager, company, role="manager")
    make_member(db, worker, company)
    as_user(client, manager, company)
    log = make_work_log(db, worker, company)
    return SimpleNamespace(user=manager, worker=worker, company=company, log=log)


def _own_worker(client, db):
    """Worker unico de una empresa autonoma (edita sus propias tarifas y ajustes)."""
    company = make_company(db, is_managed=False)
    user = make_user(db)
    make_member(db, user, company)
    as_user(client, user, company)
    return SimpleNamespace(user=user, company=company)


def _password_user(client, db):
    password = secrets.token_urlsafe()
    user = make_user(db, password=password)
    as_user(client, user)
    return SimpleNamespace(user=user, password=password)


def _module(client, db):
    ctx = _pa(client, db)
    ctx.module = models.AppModule(code_name=f"m_{uuid.uuid4().hex[:8]}", name="Modulo", is_active=True)
    db.add(ctx.module)
    db.commit()
    return ctx


def _subscription(client, db):
    ctx = _module(client, db)
    ctx.sub = models.ModuleSubscription(
        module_id=ctx.module.id, company_id=ctx.company.id, status=models.SubscriptionStatus.active
    )
    db.add(ctx.sub)
    db.commit()
    return ctx


def _push_manager(client, db):
    """Manager de una empresa con el modulo push_notifications activo (R-ACC-24)."""
    ctx = _manager(client, db)
    # Con PostgreSQL las migraciones ya siembran el modulo: se reutiliza.
    module = db.scalar(select(models.AppModule).where(models.AppModule.code_name == "push_notifications"))
    if module is None:
        module = models.AppModule(code_name="push_notifications", name="Notificaciones push")
        db.add(module)
    module.is_active = True
    db.commit()
    db.add(
        models.ModuleSubscription(
            module_id=module.id, company_id=ctx.company.id, status=models.SubscriptionStatus.active
        )
    )
    db.commit()
    return ctx


def _typed_worker(client, db):
    """Como _own_worker, con un tipo de turno cuya clave es el texto valido (para tarifas)."""
    ctx = _own_worker(client, db)
    ctx.company.worklog_definitions = {**_definitions(key=OK), **_definitions(key="particular")}
    db.commit()
    return ctx


def _two_factor(enabled, scope):
    """Usuario con secreto TOTP, para que el codigo llegue a la verificacion."""

    def setup(client, db):
        user = make_user(db)
        user.otp_secret = auth.encrypt_secret(pyotp.random_base32())
        user.is_2fa_enabled = enabled
        db.commit()
        as_user(client, user, scope=scope)
        return SimpleNamespace(user=user)

    return setup


def _reset(client, db):
    client.cookies.clear()
    return SimpleNamespace(token=auth.create_reset_token(make_user(db).email))


# --- Cuerpos ---


def _email():
    return f"n_{uuid.uuid4().hex[:8]}@example.com"


def _log_body(c, **extra):
    return {
        "company_id": str(c.company.id),
        "type": "particular",
        "start_date": "2026-02-01",
        "end_date": "2026-02-01",
        "start_time": "09:00",
        "end_time": "10:00",
        **extra,
    }


def _definitions(key="clases", label="Clases", option="Extra"):
    return {key: {"unit": "hours", "label": label, "options": [{"name": option}], "is_active": True}}


def _keeping_used(value):
    """Conserva el tipo 'particular', que tiene turnos registrados y no se puede borrar (409)."""
    if value and all(isinstance(v, dict) and "unit" in v for v in value.values()):
        return {**_definitions(key="particular", label="Particular"), **value}
    return value


def _company_body(**extra):
    return {"name": f"Escuela {uuid.uuid4().hex[:6]}", "tax_config": {}, **extra}


def _templates(field, t):
    item = {"title": "Turno", "body": "Cuerpo"}
    templates = {name: dict(item) for name in ("work_log_assigned", "work_log_changed", "work_log_cancelled")}
    templates["work_log_assigned"][field] = t
    return {"mode": "manual", "email_fallback": False, "templates": templates}


def _preferences(t):
    return {
        "push_enabled": True,
        "push_work_logs": True,
        "push_broadcasts": True,
        "quiet_hours": {"start": "22:00", "end": "07:00", "timezone": t},
    }


# --- Casos ---

CASES = []


def case(cid, setup, method, path, field, body, ok=None):
    """`ok` es el codigo esperado con texto valido; None si el campo no admite texto libre valido."""
    CASES.append(pytest.param(setup, method, path, field, body, ok, id=cid))


# Perfil y usuarios
for f in ("first_name", "last_name"):
    case(f"me.{f}", _user, "PUT", lambda c: "/v2/me", f, lambda c, t, f=f: {f: t}, 200)
    case(
        f"admin_user_create.{f}", _pa, "POST", lambda c: "/v2/admin/users", f,
        lambda c, t, f=f: {"email": _email(), f: t, "send_email": False}, 200,
    )
    case(
        f"admin_user_update.{f}", _pa, "PUT", lambda c: f"/v2/admin/users/{c.target.id}", f,
        lambda c, t, f=f: {f: t}, 200,
    )
    case(
        f"register.{f}", _anon, "POST", lambda c: "/v2/auth/register", f,
        lambda c, t, f=f: {
            "email": _email(), "password": secrets.token_urlsafe(), "first_name": "Ana", "last_name": "Gil", f: t,
        },
        202,
    )

# Autenticacion
case(
    "register.password", _anon, "POST", lambda c: "/v2/auth/register", "password",
    lambda c, t: {"email": _email(), "password": secrets.token_urlsafe() + t, "first_name": "A", "last_name": "B"},
    202,
)
case(
    "change_password.current_password", _password_user, "POST", lambda c: "/v2/me/change-password",
    "current_password", lambda c, t: {"current_password": t, "new_password": secrets.token_urlsafe()},
)
case(
    "change_password.new_password", _password_user, "POST", lambda c: "/v2/me/change-password", "new_password",
    lambda c, t: {"current_password": c.password, "new_password": secrets.token_urlsafe() + t}, 200,
)
case(
    "reset_password.token", _anon, "POST", lambda c: "/v2/auth/reset-password", "token",
    lambda c, t: {"token": t, "new_password": secrets.token_urlsafe()},
)
case(
    "reset_password.new_password", _reset, "POST", lambda c: "/v2/auth/reset-password", "new_password",
    lambda c, t: {"token": c.token, "new_password": secrets.token_urlsafe() + t}, 200,
)
case("verify_email.token", _anon, "POST", lambda c: "/v2/auth/verify-email", "token", lambda c, t: {"token": t})
case(
    "verify_2fa.code", _two_factor(True, "2fa_pending"), "POST", lambda c: "/v2/auth/verify-2fa", "code",
    lambda c, t: {"code": t},
)
case(
    "2fa_activate.code", _two_factor(False, "full"), "POST", lambda c: "/v2/auth/2fa/activate", "code",
    lambda c, t: {"code": t},
)
case(
    "2fa_disable.code", _two_factor(True, "full"), "POST", lambda c: "/v2/auth/2fa/disable", "code",
    lambda c, t: {"code": t},
)
for route in ("forgot-password", "resend-verification"):
    case(f"{route}.email", _anon, "POST", lambda c, r=route: f"/v2/auth/{r}", "email",
         lambda c, t: {"email": f"{t}@example.com"})
case(
    "invitation_accept.token", _user, "POST", lambda c: "/v2/invitations/accept", "token",
    lambda c, t: {"token": t},
)
case(
    "member_add.email", _pa, "POST", lambda c: f"/v2/admin/companies/{c.company.id}/members", "email",
    lambda c, t: {"email": f"{t}@example.com"},
)

# Turnos
_work_log_routes = {
    "work_log_create": ("POST", lambda c: "/v2/work-logs", lambda c: _log_body(c, user_id=str(c.worker.id)), 201),
    "work_log_bulk": (
        "POST", lambda c: "/v2/work-logs/bulk", lambda c: _log_body(c, user_ids=[str(c.worker.id)]), 201,
    ),
    "work_log_update": ("PUT", lambda c: f"/v2/work-logs/{c.log.id}", lambda c: {}, 200),
    "work_log_preview": ("POST", lambda c: f"/v2/work-logs/{c.log.id}/recalculate-preview", lambda c: {}, 200),
}
for name, (method, path, base, ok) in _work_log_routes.items():
    for suffix, field, value, ok_code in (
        ("description", "description", lambda t: t, ok),
        ("type", "type", lambda t: t, None),
        ("extra_data.value", "extra_data", lambda t: {"nota": t}, ok),
        ("extra_data.key", "extra_data", lambda t: {t: "x"}, ok),
        ("extra_data.nested", "extra_data", lambda t: {"lista": [{"n": t}]}, ok),
        ("extra_data.cantidades_key", "extra_data", lambda t: {"cantidades": {t: 1}}, ok),
    ):
        case(
            f"{name}.{suffix}", _manager, method, path, field,
            lambda c, t, base=base, field=field, value=value: {**base(c), field: value(t)}, ok_code,
        )

# Modulos y suscripciones
for f in ("code_name", "name", "description"):
    case(
        f"module_create.{f}", _pa, "POST", lambda c: "/v2/admin/modules", f,
        lambda c, t, f=f: {"code_name": f"c_{uuid.uuid4().hex[:8]}", "name": "Modulo", f: t}, 200,
    )
for f in ("name", "description"):
    case(
        f"module_update.{f}", _module, "PUT", lambda c: f"/v2/admin/modules/{c.module.id}", f,
        lambda c, t, f=f: {f: t}, 200,
    )
case(
    "subscription_create.notes", _module, "POST", lambda c: "/v2/admin/modules/subscriptions", "notes",
    lambda c, t: {"module_id": str(c.module.id), "company_id": str(c.company.id), "notes": t}, 200,
)
case(
    "subscription_update.notes", _subscription, "PUT", lambda c: f"/v2/admin/modules/subscriptions/{c.sub.id}",
    "notes", lambda c, t: {"notes": t}, 200,
)

# Empresa (PA, en /v2/companies y /v2/admin/companies)
_company_fields = (
    ("tax_config.key", "tax_config", lambda t: {t: 0.1}, True),
    ("definitions.key", "worklog_definitions", lambda t: _definitions(key=t), True),
    ("definitions.label", "worklog_definitions", lambda t: _definitions(label=t), True),
    ("definitions.option_name", "worklog_definitions", lambda t: _definitions(option=t), True),
    ("settings.key", "settings", lambda t: {t: True}, False),
    ("platform_settings.plan", "platform_settings", lambda t: {"plan": t}, True),
    ("platform_settings.modules_key", "platform_settings", lambda t: {"modules": {t: True}}, True),
)
for prefix in ("/v2/companies", "/v2/admin/companies"):
    tag = "admin_company" if "admin" in prefix else "company"
    for suffix, field, value, valid in _company_fields:
        case(
            f"{tag}_create.{suffix}", _pa, "POST", lambda c, p=prefix: p, field,
            lambda c, t, field=field, value=value: _company_body(**{field: value(t)}), 201 if valid else None,
        )
        case(
            f"{tag}_update.{suffix}", _pa, "PUT", lambda c, p=prefix: f"{p}/{c.company.id}", field,
            lambda c, t, field=field, value=value: {field: value(t)}, 200 if valid else None,
        )
    case(
        f"{tag}_update.reason", _pa, "PUT", lambda c, p=prefix: f"{p}/{c.company.id}", "reason",
        lambda c, t: {"is_active": False, "reason": t}, 200,
    )

# Empresa (manager)
for suffix, field, value, valid in _company_fields[:5]:
    case(
        f"manager_settings.{suffix}", _manager, "PUT", lambda c: f"/v2/companies/{c.company.id}/settings", field,
        lambda c, t, field=field, value=value: {field: _keeping_used(value(t))}, 200 if valid else None,
    )
for suffix, field, value, valid in _company_fields[1:4]:
    case(
        f"worklog_definitions_put.{suffix}", _manager, "PUT",
        lambda c: f"/v2/companies/{c.company.id}/worklog-definitions", field,
        lambda c, t, field=field, value=value: {field: _keeping_used(value(t))}, 200,
    )

# Tarifas y ajustes de miembro
for suffix, field, value, valid in (
    ("type_key", "rates_config", lambda t: {t: {"base_rate": 1.0}}, True),
    ("extras_key", "rates_config", lambda t: {"particular": {"extras": {t: {"value": 1.0}}}}, True),
    ("tax_overrides_key", "rates_config", lambda t: {"particular": {"tax_overrides": {t: 0.1}}}, True),
    ("extra_value", "rates_config", lambda t: {"particular": {"nota": t}}, True),
    ("extra_key", "rates_config", lambda t: {"particular": {t: "x"}}, True),
):
    case(
        f"member_rates.{suffix}", _typed_worker, "PUT",
        lambda c: f"/v2/companies/{c.company.id}/members/{c.user.id}/rates", field,
        lambda c, t, value=value: {"rates_config": value(t)}, 200 if valid else None,
    )
for suffix, value, valid in (
    ("notifications.value", lambda t: {"notifications": {"nota": t}}, True),
    ("notifications.key", lambda t: {"notifications": {t: True}}, True),
    ("ui_preferences.value", lambda t: {"ui_preferences": {"tema": [t]}}, True),
    ("ui_preferences.key", lambda t: {"ui_preferences": {t: 1}}, True),
    ("top_key", lambda t: {t: 1}, False),
):
    case(
        f"member_settings.{suffix}", _own_worker, "PUT",
        lambda c: f"/v2/companies/{c.company.id}/members/{c.user.id}/settings", "settings",
        lambda c, t, value=value: {"settings": value(t)}, 200 if valid else None,
    )

# Soporte, asistente, push, avisos y auditoria
for f in ("subject", "description", "url"):
    case(
        f"support.{f}", _user, "POST", lambda c: "/v2/support/reports", f,
        lambda c, t, f=f: {"type": "manual", "subject": "a", "description": "b", f: t}, 201,
    )
for f in ("endpoint", "method", "message", "request_id"):
    case(
        f"support.technical_detail.{f}", _user, "POST", lambda c: "/v2/support/reports", f,
        lambda c, t, f=f: {"type": "error", "technical_detail": {f: t}}, 201,
    )
case("assistant.question", _assistant_user, "POST", lambda c: "/v2/assistant/ask", "question", lambda c, t: {"question": t})
case(
    "assistant.history_content", _assistant_user, "POST", lambda c: "/v2/assistant/ask", "content",
    lambda c, t: {"question": "a", "history": [{"role": "user", "content": t}]},
)
for f in ("endpoint", "p256dh", "auth"):
    case(
        f"push_subscription.{f}", _user, "POST", lambda c: "/v2/push/subscriptions", f,
        lambda c, t, f=f: {
            "endpoint": "https://fcm.googleapis.com/fcm/send/x",
            "p256dh": secrets.token_urlsafe(),
            "auth": secrets.token_urlsafe(16),
            f: f"https://fcm.googleapis.com/fcm/send/{t}" if f == "endpoint" else t,
        },
    )
case(
    "push_preferences.timezone", _own_worker, "PUT",
    lambda c: f"/v2/companies/{c.company.id}/push-preferences/me", "timezone", lambda c, t: _preferences(t),
)
case(
    "admin_preferences.timezone", _pa, "PUT", lambda c: "/v2/admin/notification-preferences/me", "timezone",
    lambda c, t: {
        "push_enabled": True,
        "push_support_reports": True,
        "push_registrations": True,
        "push_operational_alerts": True,
        "email_support_reports": True,
        "email_operational_alerts": True,
        "quiet_hours": {"start": "22:00", "end": "07:00", "timezone": t},
    },
)
for f in ("title", "body"):
    case(
        f"notification_settings.{f}", _manager, "PUT",
        lambda c: f"/v2/companies/{c.company.id}/notification-settings", f,
        lambda c, t, f=f: _templates(f, t),
    )
for f in ("title", "body", "url"):
    case(
        f"broadcast.{f}", _push_manager, "POST", lambda c: f"/v2/companies/{c.company.id}/notifications/broadcast",
        f, lambda c, t, f=f: {"recipients": "all", "title": "a", "body": "b", f: f"/{t}" if f == "url" else t},
    )
case(
    "audit_purge.reason", _pa, "POST", lambda c: "/v2/admin/audit-logs/purge", "reason",
    lambda c, t: {"before": "2020-01-01T00:00:00Z", "reason": t},
)


# --- Tests ---


def _snapshot(db):
    """Contenido de todas las tablas, para comprobar que una peticion rechazada no deja efectos."""
    db.expire_all()
    return {
        table.name: sorted(repr(tuple(row)) for row in db.execute(select(table)))
        for table in Base.metadata.sorted_tables
    }


def _send(client, method, path, payload):
    # json.dumps con ensure_ascii (por defecto) escapa el surrogate como \ud800 en texto ASCII.
    return client.request(method, path, content=json.dumps(payload).encode("ascii"), headers=JSON_HEADERS)


@pytest.mark.parametrize("setup,method,path,field,body,ok", CASES)
def test_surrogate_suelto_responde_422_sin_efectos(client, db, setup, method, path, field, body, ok):
    # #722: surrogate suelto en un campo de entrada -> 422 con loc del campo, sin efectos en BD.
    ctx = setup(client, db)
    url, payload = path(ctx), body(ctx, SUR)
    before = _snapshot(db)

    resp = _send(client, method, url, payload)

    assert resp.status_code == 422, f"{resp.status_code} {resp.text[:300]}"
    detail = resp.json()["detail"]
    assert isinstance(detail, list), detail
    assert any(field in err["loc"] for err in detail), detail
    assert _snapshot(db) == before


@pytest.mark.parametrize("setup,method,path,field,body,ok", [p for p in CASES if p.values[-1] is not None])
def test_emoji_zwj_y_pares_surrogate_validos_se_aceptan(client, db, setup, method, path, field, body, ok):
    # #722: emojis con U+200D y pares surrogate validos escapados siguen siendo texto valido.
    ctx = setup(client, db)

    resp = _send(client, method, path(ctx), body(ctx, OK))

    assert resp.status_code == ok, f"{resp.status_code} {resp.text[:300]}"


# --- Login por formulario multipart (#722, revision de seguridad) ---
# POST /v2/auth/token recibe username, password y company_id como Form, fuera de V2Model.
# El texto "ab\ud800cd" (escape literal) se decodifica a un surrogate suelto con charset=unicode_escape.

LOGIN_BOUNDARY = "B"
LOGIN_HEADERS = {"Content-Type": f"multipart/form-data; boundary={LOGIN_BOUNDARY}; charset=unicode_escape"}
SUR_LITERAL = "ab\\ud800cd"


def _login_multipart(campos):
    partes = [
        f'--{LOGIN_BOUNDARY}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'
        for nombre, valor in campos.items()
    ]
    partes.append(f"--{LOGIN_BOUNDARY}--\r\n")
    return "".join(partes).encode("ascii")


@pytest.mark.parametrize("campo", ["username", "password", "company_id"])
def test_login_multipart_surrogate_suelto_responde_422_sin_efectos(client, db, campo):
    # #722: un surrogate suelto en un campo Form del login -> 422 con loc ["body", campo], sin 500 ni efectos.
    ctx = _password_user(client, db)
    client.cookies.clear()
    campos = {"username": ctx.user.email, "password": ctx.password}
    campos[campo] = SUR_LITERAL
    before = _snapshot(db)

    resp = client.post("/v2/auth/token", content=_login_multipart(campos), headers=LOGIN_HEADERS)

    assert resp.status_code == 422, f"{resp.status_code} {resp.text[:300]}"
    detail = resp.json()["detail"]
    assert isinstance(detail, list), detail
    assert [err["loc"] for err in detail] == [["body", campo]], detail
    assert all("input" not in err for err in detail), detail
    assert ctx.password not in resp.text
    assert _snapshot(db) == before
