"""Dorado congelado del calculo de importes (#230).

`fixtures/calculation_golden.json` se genero ejecutando `crud.calculate_dynamic_work_log` en el commit
3210b9e (antes de #230) sobre la rejilla GRID de test_calculation_parity.py y sobre CASOS_LIMITE. Es el
oraculo congelado y persistible del comportamiento: el dominio debe reproducir cada salida byte a byte al
serializarla con json.dumps (claves, orden de claves, etiquetas de display_lines, tipos int/float).
La rejilla de paridad sigue con su oraculo independiente para importes; este fichero no lo sustituye.

Reglas que fija el dorado (cada caso compara importes y snapshot completos):
- R-TAR-05: `is_gross` del miembro por kwarg; R-TAR-09: impuestos efectivos empresa + overrides;
  R-TAR-10: empresa sin impuestos (bruto = neto con tarifa bruta).
- R-TAR-11: importe base por unidad; R-TAR-12: tarifa bruta; R-TAR-13: tarifa neta, tambien con S >= 1;
  R-TAR-14: Decimal con ROUND_HALF_UP a 2 decimales.
- R-TAR-15: snapshot persistible (`definition`, `rate_applied`, `display_lines`, `calculations`,
  `tax_applied`, `version`).
- R-TAR-17: pluses fijos y por unidad (`per_unit` solo si es True); R-TAR-18: solo los pluses activados.
- R-TUR-12: unidad `days` sin fechas lanza error; R-TUR-13: tipo inexistente o desactivado;
  R-TUR-14: `MissingRateError` del dominio; R-TUR-16 y R-TUR-17: `gross_amount` y `net_amount` los fija el
  motor del servidor a partir de tarifa e impuestos.
"""

import ast
import copy
import enum
import inspect
import json
from datetime import date, time, timedelta
from pathlib import Path

import contracts
import pytest
from src.work_log.domain.services.work_log_calculation_service import calculate_work_log

from tests.work_log.test_calculation_parity import GRID

DORADO = Path(__file__).parent / "fixtures" / "calculation_golden.json"
DOMINIO_DIR = Path(__file__).resolve().parents[2] / "src" / "work_log" / "domain"
D1 = date(2026, 1, 10)
TAX_HABITUAL = {"IRPF": 0.15}
TARIFA_EXTRAS = {
    "dieta": {"value": 10, "per_unit": False},
    "nocturno": {"value": 1.5, "per_unit": True},
}


def _caso(
    id_: str, unidad: str, log: dict, rate: dict, tax: dict | None, is_gross: bool = False
) -> dict:
    return {"id": id_, "unidad": unidad, "log": log, "rate": rate, "tax": tax, "is_gross": is_gross}


def _log(**campos) -> dict:
    return {"start_date": D1, "end_date": D1, "extra_data": {"opciones": {}}, **campos}


CASOS_LIMITE: list[dict] = [
    _caso(
        "limite|per_unit-ausente", "hours", _log(duration_hours=2, extra_data={"opciones": {"nocturno": True}}),
        {"base_rate": 10, "extras": {"nocturno": {"value": 5}}}, TAX_HABITUAL,
    ),
    _caso(
        "limite|per_unit-string-true", "hours", _log(duration_hours=2, extra_data={"opciones": {"nocturno": True}}),
        {"base_rate": 10, "extras": {"nocturno": {"value": 5, "per_unit": "true"}}}, TAX_HABITUAL,
    ),
    _caso(
        "limite|per_unit-1", "hours", _log(duration_hours=2, extra_data={"opciones": {"nocturno": True}}),
        {"base_rate": 10, "extras": {"nocturno": {"value": 5, "per_unit": 1}}}, TAX_HABITUAL,
    ),
    _caso(
        "limite|opcion-1", "hours", _log(duration_hours=2, extra_data={"opciones": {"nocturno": 1}}),
        {"base_rate": 10, "extras": {"nocturno": {"value": 5, "per_unit": True}}}, TAX_HABITUAL,
    ),
    _caso(
        "limite|opcion-string-true", "hours", _log(duration_hours=2, extra_data={"opciones": {"dieta": "true"}}),
        {"base_rate": 10, "extras": {"dieta": {"value": 10, "per_unit": False}}}, TAX_HABITUAL,
    ),
    _caso(
        "limite|hours-duracion-0-horas", "hours", _log(duration_hours=0, start_time=time(9, 0), end_time=time(11, 30)),
        {"base_rate": 12.5}, TAX_HABITUAL,
    ),
    _caso(
        "limite|hours-duracion-negativa", "hours",
        _log(duration_hours=-2, start_time=time(9, 0), end_time=time(11, 30)), {"base_rate": 12.5}, TAX_HABITUAL,
    ),
    _caso(
        "limite|hours-medianoche-duracion-none", "hours",
        _log(duration_hours=None, start_time=time(23, 30), end_time=time(1, 15)), {"base_rate": 12.5}, TAX_HABITUAL,
    ),
    _caso(
        "limite|hours-10-00-10-20", "hours", _log(start_time=time(10, 0), end_time=time(10, 20)),
        {"base_rate": 12.5}, TAX_HABITUAL,
    ),
    _caso(
        "limite|hours-segundos", "hours", _log(start_time=time(8, 0, 30), end_time=time(9, 0)),
        {"base_rate": 12.5}, TAX_HABITUAL,
    ),
    _caso("limite|hours-sin-duracion", "hours", _log(), {"base_rate": 12.5}, TAX_HABITUAL),
    _caso("limite|days-un-dia", "days", _log(), {"base_rate": 80}, TAX_HABITUAL),
    _caso(
        "limite|days-fin-antes-inicio", "days", _log(end_date=D1 - timedelta(days=3)),
        {"base_rate": 80}, TAX_HABITUAL,
    ),
    _caso(
        "limite|days-fin-inicio-mas-2", "days", _log(end_date=D1 + timedelta(days=2)),
        {"base_rate": 80}, TAX_HABITUAL,
    ),
    _caso("limite|unidad-desconocida", "sesiones", _log(), {"base_rate": 30}, TAX_HABITUAL),
    _caso("limite|fixed-base-string", "fixed", _log(), {"base_rate": "45.5"}, TAX_HABITUAL),
    _caso("limite|fixed-base-none", "fixed", _log(), {"base_rate": None}, TAX_HABITUAL),
    _caso("limite|fixed-base-vacia", "fixed", _log(), {"base_rate": ""}, TAX_HABITUAL),
    _caso("limite|fixed-base-abc", "fixed", _log(), {"base_rate": "abc"}, TAX_HABITUAL),
    _caso("limite|fixed-base-true", "fixed", _log(), {"base_rate": True}, TAX_HABITUAL),
    _caso("limite|fixed-base-nan", "fixed", _log(), {"base_rate": float("nan")}, TAX_HABITUAL),
    _caso("limite|impuestos-sucios", "hours", _log(duration_hours=2), {"base_rate": 10}, {"A": "abc", "B": 0.1}),
    _caso("limite|impuesto-cero", "hours", _log(duration_hours=2), {"base_rate": 10}, {"IRPF": 0}),
    _caso(
        "limite|neto-suma-tasas-mayor-1", "hours", _log(duration_hours=2), {"base_rate": 10}, {"A": 0.6, "B": 0.5}
    ),
    _caso(
        "limite|bruto-3-impuestos-extras", "hours",
        _log(duration_hours=4, extra_data={"opciones": {"dieta": True, "nocturno": True}}),
        {"base_rate": 12.5, "extras": copy.deepcopy(TARIFA_EXTRAS)},
        {"IRPF": 0.15, "Seguridad Social": 0.0648, "Otros impuestos": 0.02}, is_gross=True,
    ),
    _caso("limite|base-3-decimales", "hours", _log(duration_hours=1.5), {"base_rate": 12.345}, {}),
    _caso(
        "limite|extra-valor-string", "hours", _log(duration_hours=2, extra_data={"opciones": {"dieta": True}}),
        {"base_rate": 10, "extras": {"dieta": {"value": "2.5", "per_unit": False}}}, TAX_HABITUAL,
    ),
    _caso("limite|sin-impuestos-none", "hours", _log(duration_hours=2), {"base_rate": 10}, None),
]


def _desde_grid(caso) -> dict:
    return _caso(caso.id, caso.unidad, caso.log_data, caso.user_rate, caso.company_tax_config, caso.is_gross)


ENTRADAS: list[dict] = [_desde_grid(caso) for caso in GRID] + CASOS_LIMITE
IDS: list[str] = [entrada["id"] for entrada in ENTRADAS]


def _definicion(entrada: dict) -> dict:
    """Definicion del tipo de turno usada en la llamada.

    R-TAR-17: las options salen de rate.extras con el valor crudo de per_unit (solo True cuenta como
    por unidad; "true" o 1 no). Sin extras, la definicion no lleva clave options, como antes.
    """
    definicion = {"unit": entrada["unidad"], "label": entrada["unidad"], "fields": []}
    extras = entrada["rate"].get("extras")
    if extras:
        definicion["options"] = [
            {"name": nombre, "per_unit": valor.get("per_unit", False)} for nombre, valor in extras.items()
        ]
    return definicion


def invocar(funcion, entrada: dict) -> dict:
    """Llama a `funcion` con la firma de crud, con copias de la entrada."""
    return funcion(
        copy.deepcopy(entrada["log"]),
        _definicion(entrada),
        copy.deepcopy(entrada["rate"]),
        copy.deepcopy(entrada["tax"]),
        is_gross=entrada["is_gross"],
    )


def _esperado(dorado: dict, entrada: dict) -> dict:
    """Copia del dorado, con snapshot.definition sustituida por la definicion usada (R-TAR-15).

    El dorado se genero con la definicion antigua (sin options). Sin ajustes de plus: ver _normaliza_pluses.
    """
    esperado = copy.deepcopy(dorado[entrada["id"]])
    esperado["snapshot"]["definition"] = _definicion(entrada)
    return esperado


def _normaliza_pluses(obtenido: dict, esperado: dict) -> dict:
    """Ajusta el dorado a la salida con cantidad por plus (#548, R-TAR-20). Devuelve `esperado` ajustado.

    El dorado usa la etiqueta "Extra: <plus>" y no tiene extras_detail. Solo se sustituyen dos cosas, ambas
    comprobadas con assert: (1) la etiqueta de cada linea extra, si el value coincide y la etiqueta nueva empieza
    por "Plus <plus>:" con la misma clave; (2) calculations.extras_detail, si sus amount coinciden con
    calculations.extras del dorado. Los importes siguen comparandose byte a byte.
    """
    lineas_obtenidas = [linea for linea in obtenido["snapshot"]["display_lines"] if linea["type"] == "extra"]
    lineas_esperadas = [linea for linea in esperado["snapshot"]["display_lines"] if linea["type"] == "extra"]
    assert len(lineas_obtenidas) == len(lineas_esperadas)
    for obtenida, esperada in zip(lineas_obtenidas, lineas_esperadas):
        assert esperada["label"].startswith("Extra: ")
        clave = esperada["label"][len("Extra: ") :]
        assert obtenida["value"] == esperada["value"]
        assert obtenida["label"].startswith(f"Plus {clave}:")
        esperada["label"] = obtenida["label"]

    calc_obtenido = obtenido["snapshot"]["calculations"]
    calc_esperado = esperado["snapshot"]["calculations"]
    detalle = calc_obtenido["extras_detail"]
    assert {clave: d["amount"] for clave, d in detalle.items()} == calc_esperado["extras"]
    calc_esperado["extras_detail"] = detalle
    return esperado


def _servicio():
    from src.work_log.domain.services import work_log_calculation_service as servicio

    return servicio


def _entrada(id_: str) -> dict:
    return next(entrada for entrada in ENTRADAS if entrada["id"] == id_)


@pytest.fixture(scope="module")
def dorado() -> dict:
    return json.loads(DORADO.read_text(encoding="utf-8"))


def test_ids_de_entradas_son_unicos():
    assert len(set(IDS)) == len(IDS), "los ids de entrada deben ser unicos"


def test_dorado_contiene_exactamente_los_ids_de_entrada(dorado):
    # #230: el dorado no puede sobrar ni faltar casos respecto a la rejilla y a CASOS_LIMITE
    assert len(dorado) == len(IDS)
    assert set(dorado) == set(IDS)


@pytest.mark.parametrize("entrada", ENTRADAS, ids=IDS)
def test_dominio_reproduce_el_dorado(entrada, dorado):
    # #230: sin cambio de comportamiento; comparacion de cadena (tipos, orden de claves, etiquetas)
    obtenido = invocar(_servicio().calculate_work_log, entrada)
    assert json.dumps(obtenido) == json.dumps(_normaliza_pluses(obtenido, _esperado(dorado, entrada)))


@pytest.mark.parametrize("entrada", ENTRADAS, ids=IDS)
def test_crud_reproduce_el_dorado(entrada, dorado):
    # #230: la referencia actual sigue reproduciendo el dorado (red de seguridad del refactor)
    obtenido = invocar(calculate_work_log, entrada)
    assert json.dumps(obtenido) == json.dumps(_normaliza_pluses(obtenido, _esperado(dorado, entrada)))


def test_definicion_sin_unit_lanza_error_de_unidad():
    # R-TUR-12: un turno sin unidad definida se rechaza (422 en main.py)
    with pytest.raises(contracts.MissingWorklogUnitError):
        _servicio().calculate_work_log({}, {"label": "sin unidad"}, {"base_rate": 10}, None)


@pytest.mark.parametrize("log", [{"end_date": D1}, {"start_date": D1}, {"start_date": None, "end_date": D1}])
def test_unidad_days_sin_fechas_lanza_error_de_fechas(log):
    # R-TUR-12: unidad days exige fecha de inicio y de fin
    definicion = {"unit": "days", "label": "dias", "fields": []}
    with pytest.raises(contracts.MissingWorklogDatesError):
        _servicio().calculate_work_log(log, definicion, {"base_rate": 80}, None)


class _TipoEnum(enum.Enum):
    TURNO = "turno"


def test_resolucion_de_tipo_lanza_error_si_no_aplica():
    # R-TUR-13: tipo inexistente, defs None, entrada no dict o desactivado -> UnknownWorkLogTypeError
    from src.work_log.domain import errors

    servicio = _servicio()
    defs = {"turno": {"unit": "hours", "is_active": True}, "roto": "no-dict", "off": {"unit": "hours", "is_active": False}}
    casos_error = [(defs, "inexistente"), (None, "turno"), (defs, "roto"), (defs, "off")]
    for defs_prueba, tipo in casos_error:
        with pytest.raises(errors.UnknownWorkLogTypeError):
            servicio.resolve_worklog_type_def(defs_prueba, tipo)
    assert servicio.resolve_worklog_type_def(defs, "off", require_active=False) == defs["off"]


def test_resolucion_acepta_enum_y_get_worklog_unit():
    # R-TUR-13: el tipo puede llegar como enum con .value; sin unit -> MissingWorklogUnitError
    servicio = _servicio()
    defs = {"turno": {"unit": "days", "is_active": True}}
    assert servicio.resolve_worklog_type_def(defs, _TipoEnum.TURNO) == defs["turno"]
    assert servicio.get_worklog_unit({"unit": "days"}) == "days"
    with pytest.raises(contracts.MissingWorklogUnitError):
        servicio.get_worklog_unit({})


def test_aislamiento_entre_empresas_con_llamadas_intercaladas():
    # #230 aislamiento multiempresa: cada resultado depende solo de la config de empresa recibida
    calcular = _servicio().calculate_work_log
    tarifa = {"base_rate": 20, "extras": {"dieta": {"value": 10, "per_unit": False}}}
    log = {"duration_hours": 8, "extra_data": {"opciones": {"dieta": True}}}
    impuestos_a = {"IRPF": 0.15}
    impuestos_b = {"IRPF": 0.02, "SS": 0.0648}
    a1 = calcular(copy.deepcopy(log), {"unit": "hours"}, copy.deepcopy(tarifa), dict(impuestos_a), is_gross=True)
    b1 = calcular(copy.deepcopy(log), {"unit": "hours"}, copy.deepcopy(tarifa), dict(impuestos_b), is_gross=True)
    a2 = calcular(copy.deepcopy(log), {"unit": "hours"}, copy.deepcopy(tarifa), dict(impuestos_a), is_gross=True)
    b2 = calcular(copy.deepcopy(log), {"unit": "hours"}, copy.deepcopy(tarifa), dict(impuestos_b), is_gross=True)
    assert a1 == a2
    assert b1 == b2
    assert a1["net_amount"] != b1["net_amount"]
    assert a1["snapshot"]["tax_applied"] != b1["snapshot"]["tax_applied"]


def test_firma_no_recibe_id_de_empresa():
    # #230: el dominio recibe la configuracion de la empresa, no su identificador
    parametros = inspect.signature(_servicio().calculate_work_log).parameters
    assert "company_id" not in parametros
    assert {nombre for nombre in parametros if "company" in nombre} <= {"company_def", "company_tax_config"}


def test_dominio_no_importa_infraestructura():
    # #230 pureza: el dominio no importa modelos, schemas, SQLAlchemy, FastAPI ni Redis
    prohibidos = {"models", "schemas", "sqlalchemy", "fastapi", "redis_config"}
    ficheros = list(DOMINIO_DIR.rglob("*.py"))
    assert ficheros, f"no hay ficheros de dominio en {DOMINIO_DIR}"
    culpables = []
    for fichero in ficheros:
        arbol = ast.parse(fichero.read_text(encoding="utf-8"), filename=str(fichero))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                modulos = [alias.name for alias in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
                modulos = [nodo.module]
            else:
                continue
            culpables += [f"{fichero.name}: {m}" for m in modulos if m.split(".")[0] in prohibidos]
    assert culpables == []


def test_calculo_no_muta_los_argumentos():
    # #230 sin estado: la entrada no cambia y dos llamadas iguales dan el mismo resultado
    entrada = _entrada("limite|bruto-3-impuestos-extras")
    log = copy.deepcopy(entrada["log"])
    definicion = {"unit": "hours", "label": "hours", "fields": []}
    tarifa = copy.deepcopy(entrada["rate"])
    impuestos = copy.deepcopy(entrada["tax"])
    antes = copy.deepcopy((log, definicion, tarifa, impuestos))
    primero = _servicio().calculate_work_log(log, definicion, tarifa, impuestos, is_gross=True)
    segundo = _servicio().calculate_work_log(log, definicion, tarifa, impuestos, is_gross=True)
    assert (log, definicion, tarifa, impuestos) == antes
    assert primero == segundo
