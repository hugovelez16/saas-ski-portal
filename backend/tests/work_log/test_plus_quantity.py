"""
Cantidad por plus "por unidad" en el turno (#548).

Un turno puede fijar la cantidad de cada plus por unidad en `extra_data.cantidades = {plus: numero}`, junto a
`extra_data.opciones = {plus: True}`. Este modulo fija el motor de calculo (`calculate_work_log`) y la validacion
de esquema de la API v2 (`WorkLogBaseIn`, `WorkLogUpdateIn`).
"""

import uuid
from datetime import date

import pytest
from pydantic import ValidationError
from routers.v2.work_log_schemas import WorkLogBaseIn, WorkLogUpdateIn
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log

START = date(2026, 1, 10)
END = date(2026, 1, 12)  # 3 dias incluidos

# Tipo por dias: nocturnidad por unidad, dieta fija (R-TAR-17)
DIAS_DEF = {
    "unit": "days",
    "options": [{"name": "nocturnidad", "per_unit": True}, {"name": "dieta", "per_unit": False}],
}
TARIFA = {"base_rate": 100, "extras": {"nocturnidad": {"value": 15}, "dieta": {"value": 10}}}
OPCIONES_CASO = {"nocturnidad": True, "dieta": True}


def _calc(extra_data, *, rate=TARIFA, company_def=DIAS_DEF, tax=None):
    """Calcula un turno de 3 dias sin impuestos y en neto (is_gross False)."""
    log = {"type": "tutorial", "start_date": START, "end_date": END, "extra_data": extra_data}
    return calculate_work_log(log, company_def, rate, tax, is_gross=False)


def _lineas_extra(resultado):
    return [linea for linea in resultado["snapshot"]["display_lines"] if linea["type"] == "extra"]


# --- Motor: importes (R-TAR-17, #548 reglas 1 y 2) ---


def test_caso_issue_548_nocturnidad_por_unidad_con_cantidad_y_dieta_fija():
    # R-TAR-17 / #548: 3 dias, base 100/d (300), nocturnidad 15 por unidad x 2 = 30, dieta fija 10, neto 340
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}})

    assert resultado["snapshot"]["calculations"]["base_amount"] == 300.0
    assert [linea["value"] for linea in _lineas_extra(resultado)] == [30.0, 10.0]
    assert resultado["net_amount"] == 340.0


def test_sin_cantidad_por_unidad_usa_la_duracion():
    # R-TAR-17 / #548 regla 1: sin cantidad, el plus por unidad es valor x duracion (3 dias): 45
    resultado = _calc({"opciones": OPCIONES_CASO})

    assert [linea["value"] for linea in _lineas_extra(resultado)] == [45.0, 10.0]
    assert resultado["net_amount"] == 355.0


def test_cantidad_decimal_medio_admitida():
    # R-TAR-17 / #548 regla 1: cantidad 0.5 admitida: 15 x 0.5 = 7.50
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 0.5}})

    assert _lineas_extra(resultado)[0]["value"] == 7.5
    assert resultado["net_amount"] == 317.5


def test_cantidad_cero_es_valida_y_da_importe_cero():
    # R-TAR-17 / #548 regla 1 (borde): cantidad 0 es un valor valido y el plus vale 0
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 0}})

    assert _lineas_extra(resultado)[0]["value"] == 0.0
    assert resultado["net_amount"] == 310.0


def test_redondeo_a_centimos_half_up():
    # R-TAR-17 / #548 regla 1: 0.01 x 0.5 = 0.005 se redondea a 0.01 (ROUND_HALF_UP)
    tarifa = {"base_rate": 0, "extras": {"nocturnidad": {"value": 0.01}}}
    resultado = _calc({"opciones": {"nocturnidad": True}, "cantidades": {"nocturnidad": 0.5}}, rate=tarifa)

    assert resultado["net_amount"] == 0.01


def test_plus_fijo_ignora_la_cantidad():
    # #548 regla 2: la dieta es fija; una cantidad 5 no multiplica: importe 10
    resultado = _calc({"opciones": {"dieta": True}, "cantidades": {"dieta": 5}})

    assert _lineas_extra(resultado)[0]["value"] == 10.0
    assert resultado["net_amount"] == 310.0


def test_cantidad_de_plus_no_activado_no_suma():
    # #548 regla 2: cantidad de nocturnidad con la opcion desactivada se ignora (solo suma la dieta)
    resultado = _calc({"opciones": {"nocturnidad": False, "dieta": True}, "cantidades": {"nocturnidad": 2}})

    assert resultado["net_amount"] == 310.0
    assert resultado["snapshot"]["calculations"]["extras"] == {"dieta": 10.0}


@pytest.mark.parametrize("cantidad", ["2", None, True, False, -1])
def test_cantidad_no_valida_guardada_se_ignora_y_usa_duracion(cantidad):
    # #548 regla 6: el motor es tolerante; cadena, None, bool o negativo se ignoran y se usa la duracion (3 dias)
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": cantidad}})

    assert _lineas_extra(resultado)[0]["value"] == 45.0
    assert resultado["net_amount"] == 355.0


# --- Motor: snapshot (#548 regla 4) ---


def test_snapshot_extras_mantiene_importes_float_por_compatibilidad():
    # #548 regla 4: calculations.extras sigue siendo {plus: importe float}
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}})

    assert resultado["snapshot"]["calculations"]["extras"] == {"nocturnidad": 30.0, "dieta": 10.0}


def test_snapshot_extras_detail_con_modo_cantidad_y_importe():
    # #548 regla 4: extras_detail con modo, precio unitario, cantidad e importe; el fijo tiene quantity 1.0
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}})

    assert resultado["snapshot"]["calculations"]["extras_detail"] == {
        "nocturnidad": {"mode": "por_unidad", "unit_price": 15.0, "quantity": 2.0, "amount": 30.0},
        "dieta": {"mode": "fijo", "unit_price": 10.0, "quantity": 1.0, "amount": 10.0},
    }


def test_snapshot_extras_detail_sin_cantidad_usa_duracion_como_quantity():
    # #548 regla 4: sin cantidad, quantity del plus por unidad es la duracion (3.0)
    resultado = _calc({"opciones": {"nocturnidad": True}})

    assert resultado["snapshot"]["calculations"]["extras_detail"] == {
        "nocturnidad": {"mode": "por_unidad", "unit_price": 15.0, "quantity": 3.0, "amount": 45.0},
    }


# --- Motor: lineas de ticket (#548 regla 5) ---


def test_linea_de_plus_por_unidad_con_cantidad():
    # #548 regla 5: etiqueta "Plus nocturnidad: 2 x 15.00€ = 30.00€" y value con el importe
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}})

    nocturnidad = next(linea for linea in _lineas_extra(resultado) if "nocturnidad" in linea["label"])
    assert nocturnidad["label"] == "Plus nocturnidad: 2 x 15.00€ = 30.00€"
    assert nocturnidad["value"] == 30.0


def test_linea_de_plus_fijo():
    # #548 regla 5: plus fijo sin cantidad en la etiqueta: "Plus dieta: fijo 10.00€"
    resultado = _calc({"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}})

    dieta = next(linea for linea in _lineas_extra(resultado) if "dieta" in linea["label"])
    assert dieta["label"] == "Plus dieta: fijo 10.00€"
    assert dieta["value"] == 10.0


@pytest.mark.parametrize(
    ("cantidad", "etiqueta", "valor"),
    [
        (0.5, "Plus nocturnidad: 0.5 x 15.00€ = 7.50€", 7.5),
        (1.25, "Plus nocturnidad: 1.25 x 15.00€ = 18.75€", 18.75),
        (2, "Plus nocturnidad: 2 x 15.00€ = 30.00€", 30.0),
        (0, "Plus nocturnidad: 0 x 15.00€ = 0.00€", 0.0),
    ],
)
def test_linea_de_cantidad_sin_ceros_sobrantes(cantidad, etiqueta, valor):
    # #548 regla 5: la cantidad se muestra sin ceros sobrantes y los importes con 2 decimales
    resultado = _calc({"opciones": {"nocturnidad": True}, "cantidades": {"nocturnidad": cantidad}})

    linea = _lineas_extra(resultado)[0]
    assert linea["label"] == etiqueta
    assert linea["value"] == valor


# --- Esquema API v2 (#548, R-TUR-17 / validacion de entrada) ---


def _base(extra_data):
    return WorkLogBaseIn(
        type="tutorial", start_date=START, end_date=END, company_id=uuid.uuid4(), extra_data=extra_data
    )


def _update(extra_data):
    return WorkLogUpdateIn(extra_data=extra_data)


ESQUEMAS = [pytest.param(_base, id="alta"), pytest.param(_update, id="edicion")]


@pytest.mark.parametrize("esquema", ESQUEMAS)
@pytest.mark.parametrize(
    "extra_data",
    [
        {"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 2}},
        {"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 0.5}},
        {"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 0}},
        {"opciones": OPCIONES_CASO, "cantidades": {"nocturnidad": 1000}},
        {"opciones": OPCIONES_CASO, "cantidades": None},
        {"opciones": OPCIONES_CASO},
    ],
    ids=["entero", "decimal", "cero", "maximo", "cantidades-null", "sin-cantidades"],
)
def test_esquema_acepta_cantidades_validas_o_ausentes(esquema, extra_data):
    # #548 regla 7 / R-TUR-17: cantidades como {str: numero} en [0, 1000], o null/ausente, se aceptan
    esquema(extra_data)


@pytest.mark.parametrize("esquema", ESQUEMAS)
@pytest.mark.parametrize(
    "cantidades",
    [
        {"nocturnidad": -1},
        {"nocturnidad": 1000.01},
        {"nocturnidad": True},
        {"nocturnidad": False},
        {"nocturnidad": "2"},
        {"nocturnidad": None},
        {"nocturnidad": float("nan")},
        {"nocturnidad": float("inf")},
        [2],
        "2",
        {"nocturnidad": 10**400},
        {f"plus{i}": 1 for i in range(51)},
    ],
    ids=[
        "negativo",
        "superior-1000",
        "bool-true",
        "bool-false",
        "cadena",
        "valor-null",
        "nan",
        "infinito",
        "lista",
        "cadena-total",
        "entero-enorme",
        "mas-de-50-pluses",
    ],
)
def test_esquema_rechaza_cantidades_no_numericas_o_fuera_de_rango(esquema, cantidades):
    # #548 regla 7 / R-TUR-17: cantidad no numerica, booleana, no finita o fuera de [0, 1000] -> ValidationError (422)
    with pytest.raises(ValidationError):
        esquema({"opciones": OPCIONES_CASO, "cantidades": cantidades})


def test_esquema_alta_acepta_extra_data_sin_clave_cantidades():
    # #548 regla 7: el alta sin cantidades sigue siendo valida (compatibilidad)
    alta = _base({"opciones": OPCIONES_CASO})

    assert alta.extra_data == {"opciones": OPCIONES_CASO}
