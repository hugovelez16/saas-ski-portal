"""
Recalculo de turnos con un plus marcado sin importe en la tarifa (#564, R-TAR-18, R-TAR-24).

POST /v2/companies/{company_id}/members/{user_id}/work-logs/recalculate-missing-extras/preview  (vista previa)
POST /v2/companies/{company_id}/members/{user_id}/work-logs/recalculate-missing-extras          (aplicar)

Un turno es candidato si su snapshot tiene un plus marcado sin importe. Se recalcula si la tarifa vigente del
miembro ya tiene importe para alguno de esos pluses; el calculo conserva tarifa base, impuestos, is_gross y
definicion del snapshot. Solo se incorpora el importe vigente del plus que faltaba.

Reglas que cubren estos tests:
- R-TAR-31: recalculo explicito por miembro y rango (366 dias como maximo); conserva base, pluses, bruto/neto e
  impuestos del snapshot; el modo por unidad sale de la definicion del snapshot o del tipo vigente.
- R-TAR-18 y R-TAR-24: plus marcado sin importe, candidatos y pendientes.
- R-TAR-23, R-ACC-70 y R-ACC-71: quien ejecuta el recalculo (manager, PA, worker solo en su tarifa y en empresa
  autonoma).
- R-TUR-20 y R-TUR-21: la vista previa calcula sin guardar y la aplicacion guarda tras confirmar.
- R-AUD-01 y R-AUD-36: un evento work_log.amount_recalculated por turno, en la misma transaccion que el cambio.
- R-ACC-47 (ver como), R-ACC-66 (suplantacion de solo lectura) y R-ACC-19 (empresa suspendida).

Importes de referencia: turnos de 2 h (10:00-12:00) con tarifa base 20 EUR/h, impuesto de empresa 10 %
(neto = bruto x 0.90) salvo que el caso indique otra cosa. Sin plus: bruto 40.00, neto 36.00.
"""

import asyncio
import copy
import uuid
from datetime import date

import access_cache
import access_policy
import models
import pytest
import src.work_log.application.use_cases.recalculate_missing_extras as recalc_module
from routers.v2.work_log_deps import get_dashboard_cache, get_recalculate_missing_extras_use_case
from src.company.application.use_cases.common import MSG_MEMBER_NOT_FOUND

from tests.factories import as_user, make_company, make_member, make_user

PA_CLAIMS = {"is_admin": True}
MANAGER_CLAIMS = {"role": "manager"}
WORKER_CLAIMS = {"role": "worker"}

AUDIT_ACTION = "work_log.amount_recalculated"
RANGE_START = "2026-01-01"
RANGE_END = "2026-01-31"
ACTIONS = ["preview", "apply"]


# --- Helpers ---


def _definitions():
    # "tutoria" tiene modo por unidad (R-TAR-17); "nocturnidad" e "idioma" son fijos.
    return {
        "particular": {
            "unit": "hours",
            "label": "Particular",
            "fields": [],
            "options": [
                {"name": "nocturnidad", "per_unit": False},
                {"name": "idioma", "per_unit": False},
                {"name": "tutoria", "per_unit": True},
            ],
        },
    }


def _company(db, *, is_managed=False, tax=0.10):
    return make_company(
        db,
        is_managed=is_managed,
        tax_config={"social_security": tax},
        worklog_definitions=_definitions(),
    )


def _rates(base=20.0, extras=None, tax_overrides=None):
    rate = {"base_rate": base, "tax_overrides": tax_overrides or {}}
    if extras is not None:
        rate["extras"] = extras
    return {"particular": rate}


def _member(db, company, *, role="worker", rates=None, is_gross=True):
    user = make_user(db)
    make_member(
        db,
        user,
        company,
        role=role,
        rates_config=rates if rates is not None else _rates(),
        is_gross=is_gross,
    )
    return user


def _set_rates(db, user, company, rates, *, is_gross=None):
    member = db.query(models.CompanyMember).filter_by(user_id=user.id, company_id=company.id).one()
    member.rates_config = rates
    if is_gross is not None:
        member.is_gross = is_gross
    db.commit()


def _set_company(db, company, **fields):
    for name, value in fields.items():
        setattr(company, name, value)
    db.commit()


def _set_member_active(db, user, company, is_active):
    member = db.query(models.CompanyMember).filter_by(user_id=user.id, company_id=company.id).one()
    member.is_active = is_active
    db.commit()


def _create_log(
    client,
    db,
    manager,
    company,
    worker,
    *,
    start="2026-01-10",
    end=None,
    start_time="10:00:00",
    end_time="12:00:00",
    opciones=None,
    cantidades=None,
):
    """Crea un turno por la API con los pluses marcados. Devuelve su id."""
    as_user(client, manager, company, claims=MANAGER_CLAIMS)
    extra_data = {"opciones": opciones or {}}
    if cantidades is not None:
        extra_data["cantidades"] = cantidades
    body = {
        "type": "particular",
        "start_date": start,
        "end_date": end or start,
        "start_time": start_time,
        "end_time": end_time,
        "user_id": str(worker.id),
        "company_id": str(company.id),
        "extra_data": extra_data,
    }
    resp = client.post("/v2/work-logs", json=body)
    assert resp.status_code == 201, resp.text
    return uuid.UUID(resp.json()["id"])


def _stored(db, log_id):
    """Relee el turno desde la BD (la sesion de test es la misma que usa la app)."""
    db.expire_all()
    return db.get(models.WorkLog, log_id)


def _snapshot(db, log_id):
    return copy.deepcopy(_stored(db, log_id).calculation_snapshot)


def _amounts(db, log_id):
    log = _stored(db, log_id)
    return {"net": float(log.net_amount), "gross": float(log.gross_amount)}


def _set_snapshot(db, log_id, snapshot):
    log = db.get(models.WorkLog, log_id)
    log.calculation_snapshot = snapshot
    db.commit()


def _audit_events(db):
    return db.query(models.AuditLog).filter_by(action=AUDIT_ACTION).all()


def _url(company, user, action):
    base = f"/v2/companies/{company.id}/members/{user.id}/work-logs/recalculate-missing-extras"
    return base + ("/preview" if action == "preview" else "")


def _call(client, action, company, user, start=RANGE_START, end=RANGE_END):
    return client.post(_url(company, user, action), json={"start_date": start, "end_date": end})


def _item(log_id, *, start, extras, current, new):
    """Item esperado. `current` y `new` son (neto, bruto)."""
    return {
        "work_log_id": str(log_id),
        "type": "particular",
        "start_date": start,
        "end_date": start,
        "extras": extras,
        "current_net_amount": current[0],
        "current_gross_amount": current[1],
        "new_net_amount": new[0],
        "new_gross_amount": new[1],
    }


# --- 1. Calculo: vista previa sin escrituras y aplicar ---


def test_preview_devuelve_importes_y_no_escribe_nada(client, db):
    # R-TUR-20, R-TUR-21, R-TAR-31: la vista previa calcula 36.00/40.00 -> 40.50/45.00 (plus de 5 EUR) y no escribe
    # turno, snapshot ni auditoria
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    snapshot_before = _snapshot(db, log_id)
    audit_before = len(_audit_events(db))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "preview", company, worker)

    assert resp.status_code == 200, resp.text
    # R-TAR-30: sin total neto en la respuesta; solo totales brutos
    assert resp.json() == {
        "items": [
            _item(log_id, start="2026-01-10", extras=["nocturnidad"], current=(36.0, 40.0), new=(40.5, 45.0))
        ],
        "count": 1,
        "pending_count": 0,
        "current_gross_total": 40.0,
        "new_gross_total": 45.0,
    }
    assert _amounts(db, log_id) == amounts_before
    assert _snapshot(db, log_id) == snapshot_before
    assert len(_audit_events(db)) == audit_before


def test_aplicar_devuelve_mismos_importes_y_guarda_turno_y_snapshot(client, db):
    # R-TUR-20, R-TUR-21, R-TAR-31: aplicar da los mismos importes que la vista previa y los guarda en el turno y en
    # el snapshot
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "items": [
            _item(log_id, start="2026-01-10", extras=["nocturnidad"], current=(36.0, 40.0), new=(40.5, 45.0))
        ],
        "count": 1,
        "pending_count": 0,
        "current_gross_total": 40.0,
        "new_gross_total": 45.0,
    }
    assert _amounts(db, log_id) == {"net": 40.5, "gross": 45.0}
    snapshot = _snapshot(db, log_id)
    assert "missing_extras" not in snapshot
    assert snapshot["calculations"]["extras"] == {"nocturnidad": 5.0}
    assert snapshot["calculations"]["gross"] == 45.0
    assert snapshot["calculations"]["net"] == 40.5


# --- 2. Conservacion de tarifa base, impuestos e is_gross del snapshot ---


def test_recalculo_conserva_base_impuestos_e_is_gross_del_snapshot(client, db):
    # R-TAR-15, R-TAR-24: base 20, impuesto 10 % e is_gross True del snapshot; los cambios posteriores no se usan
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    # Cambios posteriores: base 50, is_gross False, impuesto de empresa 20 % e impuesto de tarifa 5 %.
    # Si se usaran, el bruto seria 105 (50 x 2 + 5) y no 45.
    _set_company(db, company, tax_config={"social_security": 0.20})
    _set_rates(
        db,
        worker,
        company,
        _rates(base=50.0, extras={"nocturnidad": {"value": 5.0}}, tax_overrides={"social_security": 0.05}),
        is_gross=False,
    )
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == [
        _item(log_id, start="2026-01-10", extras=["nocturnidad"], current=(36.0, 40.0), new=(40.5, 45.0))
    ]
    assert _amounts(db, log_id) == {"net": 40.5, "gross": 45.0}
    snapshot = _snapshot(db, log_id)
    assert snapshot["rate_applied"]["base_rate"] == 20.0
    assert snapshot["rate_applied"]["is_gross"] is True
    assert snapshot["tax_applied"] == {"social_security": 0.10}


# --- 3. Plus por unidad ---


def test_plus_por_unidad_usa_extra_data_cantidades(client, db):
    # R-TAR-20, R-TAR-17: tutoria por unidad con cantidad 3 x 4 EUR = 12; base 40 -> bruto 52.00, neto 46.80
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(
        client, db, manager, company, worker, opciones={"tutoria": True}, cantidades={"tutoria": 3}
    )
    _set_rates(db, worker, company, _rates(extras={"tutoria": {"value": 4.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == [
        _item(log_id, start="2026-01-10", extras=["tutoria"], current=(36.0, 40.0), new=(46.8, 52.0))
    ]
    assert _amounts(db, log_id) == {"net": 46.8, "gross": 52.0}


def test_plus_por_unidad_sin_cantidad_usa_la_duracion(client, db):
    # R-TAR-17: sin cantidad, el plus por unidad usa la duracion del turno: 2 h x 4 EUR = 8; bruto 48.00, neto 43.20
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"tutoria": True})
    _set_rates(db, worker, company, _rates(extras={"tutoria": {"value": 4.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == [
        _item(log_id, start="2026-01-10", extras=["tutoria"], current=(36.0, 40.0), new=(43.2, 48.0))
    ]
    assert _amounts(db, log_id) == {"net": 43.2, "gross": 48.0}


# --- 4. Tarifa neta ---


def test_tarifa_neta_recalcula_con_importe_neto_y_bruto_derivado(client, db):
    # R-TAR-15: is_gross False. Creacion: neto 40.00, bruto 40 / 0.90 = 44.44. Con plus 5: neto 45.00, bruto 50.00
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company, is_gross=False)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "items": [
            _item(log_id, start="2026-01-10", extras=["nocturnidad"], current=(40.0, 44.44), new=(45.0, 50.0))
        ],
        "count": 1,
        "pending_count": 0,
        "current_gross_total": 44.44,
        "new_gross_total": 50.0,
    }
    assert _amounts(db, log_id) == {"net": 45.0, "gross": 50.0}


# --- 5. Snapshot antiguo ---


def test_snapshot_antiguo_sin_missing_extras_y_opciones_cadena_usa_modo_vigente(client, db):
    # R-TAR-17: snapshot anterior a #484 y #554 (opciones como cadenas, sin missing_extras). Es candidato y el
    # plus tutoria usa el modo por unidad del tipo vigente: 2 h x 4 EUR = 8; bruto 48.00, neto 43.20
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"tutoria": True})
    old_snapshot = _snapshot(db, log_id)
    old_snapshot.pop("missing_extras", None)
    old_snapshot["definition"]["options"] = ["nocturnidad", "idioma", "tutoria"]
    _set_snapshot(db, log_id, old_snapshot)
    _set_rates(db, worker, company, _rates(extras={"tutoria": {"value": 4.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == [
        _item(log_id, start="2026-01-10", extras=["tutoria"], current=(36.0, 40.0), new=(43.2, 48.0))
    ]
    assert _amounts(db, log_id) == {"net": 43.2, "gross": 48.0}


# --- 6. Varios pluses que faltan ---


def test_dos_pluses_faltantes_suma_el_que_tiene_importe_y_deja_el_otro_pendiente(client, db):
    # R-TAR-18: nocturnidad tiene importe (5) e idioma no: suma 5 y idioma sigue en missing_extras
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True, "idioma": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["items"] == [
        _item(log_id, start="2026-01-10", extras=["nocturnidad"], current=(36.0, 40.0), new=(40.5, 45.0))
    ]
    assert body["count"] == 1
    assert body["pending_count"] == 0
    assert _amounts(db, log_id) == {"net": 40.5, "gross": 45.0}
    assert _snapshot(db, log_id)["missing_extras"] == ["idioma"]


def test_ninguno_con_importe_no_se_toca_y_cuenta_como_pendiente(client, db):
    # R-TAR-18: sin ningun plus faltante con importe el turno no se toca y suma en pending_count
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True, "idioma": True})
    amounts_before = _amounts(db, log_id)
    snapshot_before = _snapshot(db, log_id)
    audit_before = len(_audit_events(db))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    for action in ACTIONS:
        resp = _call(client, action, company, worker)
        assert resp.status_code == 200, resp.text
        assert resp.json() == {
            "items": [],
            "count": 0,
            "pending_count": 1,
            "current_gross_total": 0.0,
            "new_gross_total": 0.0,
        }

    assert _amounts(db, log_id) == amounts_before
    assert _snapshot(db, log_id) == snapshot_before
    assert len(_audit_events(db)) == audit_before


# --- 7. Turnos que no son candidatos o quedan fuera del rango ---


def test_solo_recalcula_candidatos_dentro_del_rango_incluidos_los_que_solapan_el_borde(client, db):
    # R-TAR-18: sin plus pendiente, fuera del rango o sin snapshot no cambian; los que solapan el borde si entran
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    # Pendientes que no deben recalcularse
    sin_plus = _create_log(client, db, manager, company, worker, start="2026-01-05", opciones={"nocturnidad": False})
    fuera_despues = _create_log(client, db, manager, company, worker, start="2026-02-10", opciones={"nocturnidad": True})
    fuera_antes = _create_log(client, db, manager, company, worker, start="2025-12-30", end="2025-12-31",
                              opciones={"nocturnidad": True})
    sin_snapshot = _create_log(client, db, manager, company, worker, start="2026-01-15", opciones={"nocturnidad": True})
    _set_snapshot(db, sin_snapshot, None)
    # Pendientes que si deben entrar por solapar el borde del rango
    borde_inicio = _create_log(client, db, manager, company, worker, start="2025-12-31", end="2026-01-01",
                               opciones={"nocturnidad": True})
    borde_fin = _create_log(client, db, manager, company, worker, start="2026-01-31", end="2026-02-01",
                            opciones={"nocturnidad": True})
    # La tarifa gana importe; este turno se crea despues, ya con importe: no es candidato
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    con_importe = _create_log(client, db, manager, company, worker, start="2026-01-20", opciones={"nocturnidad": True})
    before = {
        log: (_amounts(db, log), _snapshot(db, log))
        for log in (sin_plus, fuera_despues, fuera_antes, sin_snapshot, con_importe)
    }
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Orden por fecha de inicio: el que empieza el 31/12 va primero
    assert [item["work_log_id"] for item in body["items"]] == [str(borde_inicio), str(borde_fin)]
    assert body["count"] == 2
    assert body["pending_count"] == 0
    assert body["current_gross_total"] == 80.0
    assert body["new_gross_total"] == 90.0
    for log in before:
        assert (_amounts(db, log), _snapshot(db, log)) == before[log]
    assert _amounts(db, borde_inicio) == {"net": 40.5, "gross": 45.0}
    assert _amounts(db, borde_fin) == {"net": 40.5, "gross": 45.0}


# --- 8. Permisos (access_policy.can_edit_member_rates) ---


@pytest.mark.parametrize("action", ACTIONS)
def test_manager_puede_recalcular_cualquier_miembro(client, db, action):
    # R-TAR-23: manager 200 sobre cualquier miembro de su empresa
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 1


@pytest.mark.parametrize("action", ACTIONS)
def test_platform_admin_puede_recalcular(client, db, action):
    # R-TAR-23: PA 200 sobre cualquier miembro, aunque no sea miembro de la empresa
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims=PA_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 1


@pytest.mark.parametrize("action", ACTIONS)
def test_worker_autonomo_recalcula_sus_turnos(client, db, action):
    # R-TAR-23, R-ACC-71: worker 200 sobre si mismo en empresa autonoma
    company = _company(db, is_managed=False)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 1


@pytest.mark.parametrize("action", ACTIONS)
def test_worker_no_puede_recalcular_a_otro_miembro(client, db, action):
    # R-TAR-23: worker 403 sobre otro miembro, y el turno de ese miembro no cambia
    company = _company(db, is_managed=False)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    otro = _member(db, company)
    log_id = _create_log(client, db, manager, company, otro, opciones={"nocturnidad": True})
    _set_rates(db, otro, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = _call(client, action, company, otro)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_FORBIDDEN
    assert _amounts(db, log_id) == amounts_before


@pytest.mark.parametrize("action", ACTIONS)
def test_worker_de_empresa_gestionada_recibe_403(client, db, action):
    # R-ACC-70, R-TAR-23: worker 403 en empresa gestionada aunque sea el suyo, y el turno no cambia
    company = _company(db, is_managed=True)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_MANAGED_READONLY
    assert _amounts(db, log_id) == amounts_before


@pytest.mark.parametrize("action", ACTIONS)
def test_sin_sesion_devuelve_401(client, db, action):
    # R-TAR-23: sin sesion 401; el turno no cambia
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    client.cookies.clear()

    resp = _call(client, action, company, worker)

    assert resp.status_code == 401, resp.text
    assert _amounts(db, log_id) == amounts_before


# --- 9. Aislamiento entre empresas y miembros ---


@pytest.mark.parametrize("action", ACTIONS)
def test_manager_de_otra_empresa_recibe_403(client, db, action):
    # Aislamiento: manager de la empresa B no puede recalcular miembros de la empresa A
    company_a = _company(db)
    manager_a = _member(db, company_a, role="manager")
    worker_a = _member(db, company_a)
    log_id = _create_log(client, db, manager_a, company_a, worker_a, opciones={"nocturnidad": True})
    _set_rates(db, worker_a, company_a, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    company_b = _company(db)
    manager_b = _member(db, company_b, role="manager")
    as_user(client, manager_b, company_b, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company_a, worker_a)

    assert resp.status_code == 403, resp.text
    assert _amounts(db, log_id) == amounts_before


def test_usuario_en_dos_empresas_recalcular_en_a_no_toca_b(client, db):
    # Aislamiento: el mismo usuario con turnos pendientes en A y B; recalcular en A no cambia B
    company_a = _company(db)
    company_b = _company(db)
    manager_a = _member(db, company_a, role="manager")
    manager_b = _member(db, company_b, role="manager")
    worker = _member(db, company_a)
    make_member(db, worker, company_b, role="worker", rates_config=_rates(), is_gross=True)
    log_a = _create_log(client, db, manager_a, company_a, worker, opciones={"nocturnidad": True})
    log_b = _create_log(client, db, manager_b, company_b, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company_a, _rates(extras={"nocturnidad": {"value": 5.0}}))
    _set_rates(db, worker, company_b, _rates(extras={"nocturnidad": {"value": 5.0}}))
    before_b = (_amounts(db, log_b), _snapshot(db, log_b))
    as_user(client, worker, company_a, claims=WORKER_CLAIMS)

    resp = _call(client, "apply", company_a, worker)

    assert resp.status_code == 200, resp.text
    assert [item["work_log_id"] for item in resp.json()["items"]] == [str(log_a)]
    assert _amounts(db, log_a) == {"net": 40.5, "gross": 45.0}
    assert (_amounts(db, log_b), _snapshot(db, log_b)) == before_b

    # El turno de B sigue pendiente y se recalcula al hacerlo desde B
    as_user(client, manager_b, company_b, claims=MANAGER_CLAIMS)
    resp_b = _call(client, "apply", company_b, worker)
    assert resp_b.status_code == 200, resp_b.text
    assert [item["work_log_id"] for item in resp_b.json()["items"]] == [str(log_b)]


def test_no_cambia_turnos_de_otro_miembro_de_la_misma_empresa(client, db):
    # Aislamiento: el turno pendiente de otro miembro de la misma empresa queda intacto
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    otro = _member(db, company)
    log_otro = _create_log(client, db, manager, company, otro, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    _set_rates(db, otro, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    before = (_amounts(db, log_otro), _snapshot(db, log_otro))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 0
    assert (_amounts(db, log_otro), _snapshot(db, log_otro)) == before


@pytest.mark.parametrize("action", ACTIONS)
def test_user_sin_membresia_en_la_empresa_devuelve_404(client, db, action):
    # Aislamiento: user_id sin membresia en la empresa -> 404 con el detail del miembro inexistente
    company = _company(db)
    manager = _member(db, company, role="manager")
    sin_membresia = make_user(db)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, sin_membresia)

    assert resp.status_code == 404, resp.text
    assert resp.json()["detail"] == MSG_MEMBER_NOT_FOUND


@pytest.mark.parametrize("action", ACTIONS)
def test_membresia_inactiva_devuelve_403(client, db, action):
    # R-TUR-03: membresia inactiva del miembro objetivo -> 403 (InactiveMembershipException); no cambia nada
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    _set_member_active(db, worker, company, False)
    amounts_before = _amounts(db, log_id)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 403, resp.text
    assert _amounts(db, log_id) == amounts_before


# --- 10. Auditoria e idempotencia ---


def test_aplicar_audita_un_evento_por_turno_cambiado(client, db):
    # R-AUD-01, R-AUD-36: un evento work_log.amount_recalculated por turno cambiado con actor, empresa, usuario y valores
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_1 = _create_log(client, db, manager, company, worker, start="2026-01-10", opciones={"nocturnidad": True})
    log_2 = _create_log(client, db, manager, company, worker, start="2026-01-11", opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, "apply", company, worker)

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 2
    events = {str(ev.extra_data["work_log_id"]): ev for ev in _audit_events(db)}
    assert set(events) == {str(log_1), str(log_2)}
    for log_id in (log_1, log_2):
        event = events[str(log_id)]
        assert event.actor_user_id == manager.id
        assert event.company_id == company.id
        assert event.target_user_id == worker.id
        assert event.old_value == {"gross_amount": 40.0, "net_amount": 36.0, "missing_extras": ["nocturnidad"]}
        assert event.new_value == {"gross_amount": 45.0, "net_amount": 40.5, "missing_extras": []}
        assert event.extra_data == {"work_log_id": str(log_id), "extras": ["nocturnidad"]}


def test_segunda_aplicacion_no_cambia_ni_audita_nada(client, db):
    # R-TUR-21, R-AUD-36: idempotencia; aplicar dos veces, la segunda devuelve count 0 y no crea eventos nuevos
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    as_user(client, manager, company, claims=MANAGER_CLAIMS)
    first = _call(client, "apply", company, worker)
    assert first.status_code == 200, first.text
    assert first.json()["count"] == 1
    events_after_first = len(_audit_events(db))

    second = _call(client, "apply", company, worker)

    assert second.status_code == 200, second.text
    assert second.json() == {
        "items": [],
        "count": 0,
        "pending_count": 0,
        "current_gross_total": 0.0,
        "new_gross_total": 0.0,
    }
    assert len(_audit_events(db)) == events_after_first


# --- 11. Validacion de fechas ---


@pytest.mark.parametrize("action", ACTIONS)
def test_desde_posterior_a_hasta_devuelve_422(client, db, action):
    # R-TUR-20, R-TUR-21: desde posterior a hasta -> 422 con el texto de la validacion del rango
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker, start="2026-02-01", end="2026-01-31")

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == "start_date no puede ser posterior a end_date"


@pytest.mark.parametrize("action", ACTIONS)
def test_worker_de_empresa_gestionada_con_rango_invertido_recibe_403(client, db, action):
    # R-ACC-70: el permiso se evalua antes que la validacion del rango: 403 y no 422
    company = _company(db, is_managed=True)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    amounts_before = _amounts(db, log_id)
    as_user(client, worker, company, claims=WORKER_CLAIMS)

    resp = _call(client, action, company, worker, start="2026-02-01", end="2026-01-31")

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_MANAGED_READONLY
    assert _amounts(db, log_id) == amounts_before


@pytest.mark.parametrize("action", ACTIONS)
def test_falta_un_campo_de_fecha_devuelve_422(client, db, action):
    # Fechas: falta end_date -> 422 de validacion (detail en lista)
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = client.post(_url(company, worker, action), json={"start_date": RANGE_START})

    assert resp.status_code == 422, resp.text
    assert isinstance(resp.json()["detail"], list)


@pytest.mark.parametrize("action", ACTIONS)
def test_rango_de_366_dias_contando_ambos_extremos_devuelve_200(client, db, action):
    # R-TAR-31: 366 dias como maximo contando ambos extremos; 2024 es bisiesto (1 ene - 31 dic = 366 dias)
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker, start="2024-01-01", end="2024-12-31")

    assert resp.status_code == 200, resp.text
    assert resp.json()["count"] == 0


@pytest.mark.parametrize("action", ACTIONS)
def test_rango_de_367_dias_devuelve_422(client, db, action):
    # R-TAR-31: 367 dias contando ambos extremos (1 ene 2024 - 1 ene 2025) superan el maximo
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker, start="2024-01-01", end="2025-01-01")

    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == "El periodo no puede superar 366 días"


@pytest.mark.parametrize("action", ACTIONS)
def test_fechas_fuera_de_limites_devuelven_422(client, db, action):
    # R-TAR-31: fechas fuera de los limites del dominio de turnos (anteriores a 2000) -> 422
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker, start="1999-01-01", end="1999-01-31")

    assert resp.status_code == 422, resp.text


# --- 12. Permisos de sesion: ver como, suplantacion y empresa suspendida ---


@pytest.mark.parametrize("action", ACTIONS)
def test_ver_como_recibe_403_sin_escrituras(client, db, action):
    # R-ACC-47, R-TAR-23: en "ver como" toda peticion distinta de GET responde 403; el turno no cambia
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    snapshot_before = _snapshot(db, log_id)
    audit_before = len(_audit_events(db))
    pa = make_user(db, role="admin")
    as_user(client, pa, company, claims={**PA_CLAIMS, "view_as": "manager"})

    resp = _call(client, action, company, worker)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_VIEW_AS_READONLY
    assert _amounts(db, log_id) == amounts_before
    assert _snapshot(db, log_id) == snapshot_before
    assert len(_audit_events(db)) == audit_before


@pytest.mark.parametrize("action", ACTIONS)
def test_suplantacion_de_solo_lectura_recibe_403_sin_escrituras(client, db, action):
    # R-ACC-66: durante una suplantacion toda peticion distinta de GET responde 403; el turno no cambia
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    audit_before = len(_audit_events(db))
    as_user(client, manager, company, scope="impersonated", claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_IMPERSONATION_READONLY
    assert _amounts(db, log_id) == amounts_before
    assert len(_audit_events(db)) == audit_before


@pytest.mark.parametrize("action", ACTIONS)
def test_manager_de_empresa_suspendida_recibe_403_sin_escrituras(client, db, action):
    # R-ACC-19: quien no es PA y opera sobre una empresa suspendida recibe 403; el turno no cambia
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    amounts_before = _amounts(db, log_id)
    audit_before = len(_audit_events(db))
    _set_company(db, company, is_active=False)
    # Los cambios directos en BD no invalidan la cache de acceso que usa la aplicacion tras cada peticion
    access_cache.invalidate_company(company.id)
    as_user(client, manager, company, claims=MANAGER_CLAIMS)

    resp = _call(client, action, company, worker)

    assert resp.status_code == 403, resp.text
    assert resp.json()["detail"] == access_policy.MSG_SUSPENDED
    assert _amounts(db, log_id) == amounts_before
    assert len(_audit_events(db)) == audit_before


# --- 13. Atomicidad de la auditoria ---


def test_fallo_al_confirmar_no_deja_importes_snapshots_ni_auditoria(client, db, monkeypatch):
    # R-AUD-01, R-AUD-36: el evento va en la misma transaccion que el cambio. Si el commit del recalculo falla,
    # ni importes ni snapshots cambian y no queda ninguna fila work_log.amount_recalculated.
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_1 = _create_log(client, db, manager, company, worker, start="2026-01-10", opciones={"nocturnidad": True})
    log_2 = _create_log(client, db, manager, company, worker, start="2026-01-11", opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    before = {log: (_amounts(db, log), _snapshot(db, log)) for log in (log_1, log_2)}
    as_user(client, manager, company, claims=MANAGER_CLAIMS)
    real_commit = db.commit

    def commit_con_fallo():
        # Falla el commit que persiste los turnos recalculados (hay WorkLog pendientes en la sesion); cualquier
        # commit separado de la auditoria, sin turnos pendientes, sigue funcionando y dejaria filas.
        if any(isinstance(obj, models.WorkLog) for obj in [*db.new, *db.dirty]):
            raise RuntimeError("fallo forzado en commit")
        real_commit()

    monkeypatch.setattr(db, "commit", commit_con_fallo)
    # TestClient relanza las excepciones del servidor
    with pytest.raises(RuntimeError, match="fallo forzado en commit"):
        _call(client, "apply", company, worker)
    db.rollback()

    for log in (log_1, log_2):
        assert (_amounts(db, log), _snapshot(db, log)) == before[log]
    assert _audit_events(db) == []


# --- 14. Transaccion cerrada al terminar el caso de uso (R-TAR-31: bloqueo FOR UPDATE) ---


def _run_recalc(db, company, manager, worker, *, start=date(2026, 1, 1), end=date(2026, 1, 31)):
    """Llama al caso de uso de aplicar con la sesion real, sin pasar por el router."""
    use_case = get_recalculate_missing_extras_use_case(db=db, cache=get_dashboard_cache())
    return asyncio.run(
        use_case.execute(
            actor_id=str(manager.id),
            company_id=str(company.id),
            user_id=str(worker.id),
            start_date=start,
            end_date=end,
            dry_run=False,
        )
    )


def test_aplicar_sin_cambios_cierra_la_transaccion(client, db):
    # R-TAR-31: sin turnos que cambiar no se confirma ni se deshace nada; la sesion no puede quedar con transaccion abierta
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    # Sin importe vigente: el turno queda pendiente y no hay cambios
    db.commit()

    respuesta = _run_recalc(db, company, manager, worker)

    assert respuesta["count"] == 0
    assert db.in_transaction() is False


def test_aplicar_con_cambios_cierra_la_transaccion_y_persiste_importes_y_auditoria(client, db):
    # R-TAR-31, R-AUD-36: tras aplicar la transaccion queda cerrada; importes y evento de auditoria persisten
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    log_id = _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    db.commit()

    respuesta = _run_recalc(db, company, manager, worker)

    # Se comprueba el estado de la transaccion antes de releer: una consulta la volveria a abrir
    assert db.in_transaction() is False
    assert respuesta["count"] == 1
    assert _amounts(db, log_id) == {"net": 40.5, "gross": 45.0}
    assert len(_audit_events(db)) == 1


def test_excepcion_durante_el_calculo_cierra_la_transaccion_y_se_propaga(client, db, monkeypatch):
    # R-TAR-31: una excepcion tras leer los turnos con FOR UPDATE se propaga y no deja la transaccion abierta
    company = _company(db)
    manager = _member(db, company, role="manager")
    worker = _member(db, company)
    _create_log(client, db, manager, company, worker, opciones={"nocturnidad": True})
    _set_rates(db, worker, company, _rates(extras={"nocturnidad": {"value": 5.0}}))
    db.commit()

    def calculo_con_fallo(*args, **kwargs):
        raise RuntimeError("fallo forzado en el calculo")

    monkeypatch.setattr(recalc_module, "recalculate_with_priced_extras", calculo_con_fallo)

    with pytest.raises(RuntimeError, match="fallo forzado en el calculo"):
        _run_recalc(db, company, manager, worker)
    assert db.in_transaction() is False
