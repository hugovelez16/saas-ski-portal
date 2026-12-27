"""
Pruebas unitarias de caja negra para el motor de calculo salarial y fiscal WorkLogCalculationService.
"""

import copy
from datetime import date, time, timedelta
from decimal import Decimal

import pytest
from src.work_log.domain.services.work_log_calculation_service import WorkLogCalculationService, calculate_work_log
from src.work_log.domain.value_objects.rate_definition import RateDefinition, RateExtra
from src.work_log.domain.value_objects.tax_configuration import TaxConfiguration
from src.work_log.domain.value_objects.work_duration import WorkDuration, WorkUnit

D1 = date(2026, 1, 10)


def test_calculate_hourly_rate_net_to_gross():
    # Duracion de 2 horas con tarifa neta de 20 EUR/h e IRPF del 15%
    duration = WorkDuration(unit=WorkUnit.HOURS, value=2.0)
    rate_def = RateDefinition(base_rate=Decimal("20.00"), is_gross=False)
    tax_config = TaxConfiguration(taxes={"IRPF": Decimal("0.15")})

    snapshot = WorkLogCalculationService.calculate(
        duration=duration,
        rate_definition=rate_def,
        tax_configuration=tax_config,
    )

    # Base neta = 2 * 20 = 40 EUR
    # Bruto = 40 / (1 - 0.15) = 47.06 EUR
    assert snapshot.net_amount == Decimal("40.00")
    assert snapshot.gross_amount == Decimal("47.06")
    assert snapshot.duration == 2.0
    assert len(snapshot.display_lines) >= 4


def test_calculate_daily_rate_gross_to_net_with_extras():
    # Duracion de 3 dias a 100 EUR/dia bruto, con suplemento de 10 EUR/dia y SS del 5% + IRPF del 10%
    duration = WorkDuration(unit=WorkUnit.DAYS, value=3.0)
    # R-TAR-17: el modo por unidad lo fija el tipo de turno (per_unit_options), no la tarifa
    extras = {
        "transporte": RateExtra(name="transporte", value=Decimal("10.00")),
        "dietas": RateExtra(name="dietas", value=Decimal("15.00")),
    }
    rate_def = RateDefinition(base_rate=Decimal("100.00"), is_gross=True, extras=extras)
    tax_config = TaxConfiguration(taxes={"IRPF": Decimal("0.10"), "Seguridad Social": Decimal("0.05")})

    options = {"transporte": True, "dietas": True}

    snapshot = WorkLogCalculationService.calculate(
        duration=duration,
        rate_definition=rate_def,
        tax_configuration=tax_config,
        options=options,
        per_unit_options=frozenset({"transporte"}),
    )

    # Base = 3 * 100 = 300 EUR
    # Extras = (10 * 3) + 15 = 45 EUR
    # Total Bruto = 345 EUR
    # Total deducciones (15%) = 345 * 0.15 = 51.75 EUR
    # Neto = 345 - 51.75 = 293.25 EUR
    assert snapshot.gross_amount == Decimal("345.00")
    assert snapshot.net_amount == Decimal("293.25")


def test_tax_configuration_resolves_free_keys_like_resolve_taxes():
    config = TaxConfiguration.from_dict(
        {"IRPF": 0.15, "Seguridad Social": 0.0648},
        {"IRPF": 0.10, "Otros": 0.02, "Seguridad Social": None},
    )

    assert config.taxes == {"IRPF": Decimal("0.1"), "Seguridad Social": Decimal("0.0648"), "Otros": Decimal("0.02")}
    assert config.total_tax_rate == Decimal("0.1848")


def test_tax_configuration_dirty_values_count_as_zero():
    config = TaxConfiguration.from_dict({"A": "abc", "B": float("nan"), "C": {}, "D": "", "E": 0.1})

    assert config.taxes == {
        "A": Decimal("0"),
        "B": Decimal("0"),
        "C": Decimal("0"),
        "D": Decimal("0"),
        "E": Decimal("0.1"),
    }


def test_tax_configuration_empty_is_valid():
    assert TaxConfiguration.from_dict({}, None).taxes == {}
    assert TaxConfiguration.from_dict(None, None).total_tax_rate == Decimal("0")


def test_gross_rate_deducts_all_free_taxes_and_reports_tax_applied():
    rate_def = RateDefinition(base_rate=Decimal("100.00"), is_gross=True)
    tax_config = TaxConfiguration(taxes={"A": Decimal("0.10"), "B": Decimal("0.05"), "C": Decimal("0.05")})

    snapshot = WorkLogCalculationService.calculate(
        duration=WorkDuration(unit=WorkUnit.FIXED, value=1.0), rate_definition=rate_def, tax_configuration=tax_config
    )

    assert snapshot.gross_amount == Decimal("100.00")
    assert snapshot.net_amount == Decimal("80.00")
    assert snapshot.tax_applied == {"A": Decimal("0.10"), "B": Decimal("0.05"), "C": Decimal("0.05")}
    assert [line.code for line in snapshot.display_lines if line.type == "tax"] == ["A", "B", "C"]


def test_net_rate_does_not_deduct_taxes():
    rate_def = RateDefinition.from_dict({"base_rate": 50})
    tax_config = TaxConfiguration(taxes={"IRPF": Decimal("0.20")})

    snapshot = WorkLogCalculationService.calculate(
        duration=WorkDuration(unit=WorkUnit.FIXED, value=1.0), rate_definition=rate_def, tax_configuration=tax_config
    )

    assert rate_def.is_gross is False
    assert snapshot.net_amount == Decimal("50.00")
    assert snapshot.gross_amount == Decimal("62.50")


# --- is_gross por miembro (R-TAR-05) ---


def test_rate_definition_from_dict_takes_is_gross_from_kwarg():
    # R-TAR-05: el modo bruto/neto lo decide el miembro, no la entrada de tarifa
    assert RateDefinition.from_dict({"base_rate": 50}, is_gross=True).is_gross is True
    assert RateDefinition.from_dict({"base_rate": 50}, is_gross=False).is_gross is False
    assert RateDefinition.from_dict({"base_rate": 50}).is_gross is False
    assert RateDefinition.from_dict(None, is_gross=True).is_gross is True


def test_rate_definition_from_dict_ignores_is_gross_key_in_entry():
    # R-TAR-05: la clave is_gross de la entrada se ignora
    assert RateDefinition.from_dict({"base_rate": 50, "is_gross": True}).is_gross is False
    assert RateDefinition.from_dict({"base_rate": 50, "is_gross": False}, is_gross=True).is_gross is True


def test_gross_member_deducts_taxes_through_kwarg():
    # R-TAR-05: con is_gross del miembro True se deducen los impuestos del bruto
    rate_def = RateDefinition.from_dict({"base_rate": 100}, is_gross=True)
    tax_config = TaxConfiguration(taxes={"IRPF": Decimal("0.20")})

    snapshot = WorkLogCalculationService.calculate(
        duration=WorkDuration(unit=WorkUnit.FIXED, value=1.0), rate_definition=rate_def, tax_configuration=tax_config
    )

    assert snapshot.gross_amount == Decimal("100.00")
    assert snapshot.net_amount == Decimal("80.00")


# --- Modo de calculo de pluses por tipo de turno (R-TAR-17, R-TAR-18) ---


def test_service_calculate_per_unit_option_multiplies_by_duration():
    # R-TAR-17: un plus en per_unit_options se multiplica por la duracion (3 dias x 10 = 30)
    rate_def = RateDefinition(
        base_rate=Decimal("100.00"), is_gross=False, extras={"transporte": RateExtra("transporte", Decimal("10.00"))}
    )

    snapshot = WorkLogCalculationService.calculate(
        duration=WorkDuration(unit=WorkUnit.DAYS, value=3.0),
        rate_definition=rate_def,
        tax_configuration=TaxConfiguration(taxes={}),
        options={"transporte": True},
        per_unit_options=frozenset({"transporte"}),
    )

    assert snapshot.net_amount == Decimal("330.00")


def test_service_calculate_plus_not_in_per_unit_options_is_fixed():
    # R-TAR-17: sin per_unit_options el plus se suma como importe fijo (10, no 30)
    rate_def = RateDefinition(
        base_rate=Decimal("100.00"), is_gross=False, extras={"transporte": RateExtra("transporte", Decimal("10.00"))}
    )

    snapshot = WorkLogCalculationService.calculate(
        duration=WorkDuration(unit=WorkUnit.DAYS, value=3.0),
        rate_definition=rate_def,
        tax_configuration=TaxConfiguration(taxes={}),
        options={"transporte": True},
    )

    assert snapshot.net_amount == Decimal("310.00")


def test_rate_definition_from_dict_does_not_keep_per_unit_from_entries():
    # R-TAR-17: la tarifa no lleva per_unit; la entrada del miembro solo aporta value
    rate_def = RateDefinition.from_dict({"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": True}}})

    assert rate_def.extras["plus"].value == Decimal("5")
    assert not hasattr(rate_def.extras["plus"], "per_unit")


def test_per_unit_options_from_domain_function_matches_contract_shape():
    # R-TAR-17: per_unit_options devuelve frozenset de nombres con per_unit True
    from src.work_log.domain.services.work_log_calculation_service import per_unit_options

    assert isinstance(per_unit_options({"options": [{"name": "a", "per_unit": True}]}), frozenset)


# --- Criterio de aceptacion: el modo sale del tipo de turno (R-TAR-17, R-TAR-18) ---

# Importes a mano, sin impuestos (neto = bruto). Plus de valor 5 o 7.5 para dos miembros.
# hours: 2 h x base 10 = 20. days: 3 dias x base 80 = 240. fixed: base 150, duracion 1.
CRITERIO = [
    pytest.param("hours", {"duration_hours": 2}, 10.0, True, 30.0, 35.0, id="hours-unidad"),
    pytest.param("hours", {"duration_hours": 2}, 10.0, False, 25.0, 27.5, id="hours-fijo"),
    pytest.param("days", {"end_date": D1 + timedelta(days=2)}, 80.0, True, 255.0, 262.5, id="days-unidad"),
    pytest.param("days", {"end_date": D1 + timedelta(days=2)}, 80.0, False, 245.0, 247.5, id="days-fijo"),
    pytest.param("fixed", {}, 150.0, True, 155.0, 157.5, id="fixed-unidad"),
    pytest.param("fixed", {}, 150.0, False, 155.0, 157.5, id="fixed-fijo"),
]


def _criterio_log(unit_fields, plus_on=True):
    return {"start_date": D1, "end_date": D1, **unit_fields, "extra_data": {"opciones": {"plus": plus_on}}}


@pytest.mark.parametrize(("unidad", "campos", "base", "modo", "esperado_a", "esperado_b"), CRITERIO)
def test_mismo_plus_se_calcula_segun_el_modo_del_tipo_y_no_de_la_tarifa(
    unidad, campos, base, modo, esperado_a, esperado_b
):
    # R-TAR-17: el mismo plus con importes distintos por miembro; el modo viene del tipo de turno
    tipo = {"unit": unidad, "label": unidad, "options": [{"name": "plus", "per_unit": modo}]}
    sin_impuestos = {}

    miembro_a = {"base_rate": base, "extras": {"plus": {"value": 5.0}}}
    miembro_b = {"base_rate": base, "extras": {"plus": {"value": 7.5}}}
    # Contradiccion: la tarifa dice lo contrario del tipo; no debe cambiar nada
    miembro_c = {"base_rate": base, "extras": {"plus": {"value": 5.0, "per_unit": not modo}}}

    resultado_a = calculate_work_log(_criterio_log(campos), tipo, miembro_a, sin_impuestos)
    resultado_b = calculate_work_log(_criterio_log(campos), tipo, miembro_b, sin_impuestos)
    resultado_c = calculate_work_log(_criterio_log(campos), tipo, miembro_c, sin_impuestos)

    assert resultado_a["net_amount"] == esperado_a
    assert resultado_b["net_amount"] == esperado_b
    assert resultado_c["net_amount"] == resultado_a["net_amount"]
    assert resultado_c["snapshot"]["calculations"]["extras"] == resultado_a["snapshot"]["calculations"]["extras"]


def test_per_unit_true_in_type_with_fixed_member_rate_still_multiplies():
    # R-TAR-17: el tipo manda aunque la tarifa del miembro diga per_unit False
    tipo = {"unit": "hours", "label": "H", "options": [{"name": "plus", "per_unit": True}]}
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": False}}}

    resultado = calculate_work_log(_criterio_log({"duration_hours": 2}), tipo, tarifa, {})

    assert resultado["net_amount"] == 30.0


def test_per_unit_true_in_member_rate_is_ignored_when_type_says_fixed():
    # R-TAR-17: un per_unit True en la tarifa no convierte en unidad un plus que el tipo define como fijo
    tipo = {"unit": "hours", "label": "H", "options": [{"name": "plus", "per_unit": False}]}
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": True}}}

    resultado = calculate_work_log(_criterio_log({"duration_hours": 2}), tipo, tarifa, {})

    assert resultado["net_amount"] == 25.0


def test_options_as_legacy_strings_count_as_fixed():
    # R-TAR-17: options en cadenas no tienen modo; el plus se suma como fijo aunque la tarifa diga per_unit
    tipo = {"unit": "hours", "label": "H", "options": ["plus"]}
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": True}}}

    resultado = calculate_work_log(_criterio_log({"duration_hours": 2}), tipo, tarifa, {})

    assert resultado["net_amount"] == 25.0


def test_active_plus_missing_from_options_is_summed_as_fixed():
    # R-TAR-17: un plus activado que ya no esta en options se suma como fijo (no por unidad)
    tipo = {"unit": "hours", "label": "H", "options": [{"name": "otro", "per_unit": True}]}
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": True}}}

    resultado = calculate_work_log(_criterio_log({"duration_hours": 2}), tipo, tarifa, {})

    assert resultado["net_amount"] == 25.0


def test_options_absent_or_null_in_type_sums_plus_as_fixed():
    # R-TAR-17: sin options (ausente o null) el plus es fijo
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5, "per_unit": True}}}

    for tipo in ({"unit": "hours", "label": "H"}, {"unit": "hours", "label": "H", "options": None}):
        resultado = calculate_work_log(_criterio_log({"duration_hours": 2}), tipo, copy.deepcopy(tarifa), {})
        assert resultado["net_amount"] == 25.0


def test_plus_not_activated_in_shift_is_not_summed_even_if_per_unit():
    # R-TAR-18: solo se suman los pluses activados en el turno
    tipo = {"unit": "hours", "label": "H", "options": [{"name": "plus", "per_unit": True}]}
    tarifa = {"base_rate": 10, "extras": {"plus": {"value": 5}}}

    resultado = calculate_work_log(_criterio_log({"duration_hours": 2}, plus_on=False), tipo, tarifa, {})

    assert resultado["net_amount"] == 20.0


# --- snapshot_type_def: modo por unidad desde el snapshot (R-TUR-19, R-TAR-17) ---


def _snapshot_type_def(definition, rate_applied):
    from src.work_log.domain.services.work_log_calculation_service import snapshot_type_def

    return snapshot_type_def(definition, rate_applied)


def test_snapshot_type_def_converts_string_options_using_extras_per_unit():
    # R-TUR-19: options en cadenas en su orden; el modo de cada plus sale de rate_applied.extras
    definition = {"unit": "hours", "options": ["plus", "transporte"]}
    rate_applied = {"extras": {"plus": {"value": 5, "per_unit": True}, "transporte": {"value": 3, "per_unit": False}}}

    result = _snapshot_type_def(definition, rate_applied)

    assert result["options"] == [{"name": "plus", "per_unit": True}, {"name": "transporte", "per_unit": False}]
    assert result["unit"] == "hours"


def test_snapshot_type_def_appends_per_unit_extras_missing_from_options():
    # R-TUR-19: un extra con per_unit True que no esta en options se añade al final
    definition = {"unit": "hours", "options": ["plus"]}
    rate_applied = {"extras": {"plus": {"value": 5}, "transporte": {"value": 3, "per_unit": True}}}

    result = _snapshot_type_def(definition, rate_applied)

    assert result["options"] == [{"name": "plus", "per_unit": False}, {"name": "transporte", "per_unit": True}]


def test_snapshot_type_def_counts_only_per_unit_identical_to_true():
    # R-TUR-19: la clave marca el formato antiguo, pero solo `is True` activa el modo por unidad ("true" o 1, no)
    definition = {"unit": "hours", "options": ["plus"]}
    rate_applied = {"extras": {"plus": {"value": 5, "per_unit": "true"}, "otro": {"value": 2, "per_unit": 1}}}

    assert _snapshot_type_def(definition, rate_applied)["options"] == [
        {"name": "plus", "per_unit": False},
        {"name": "otro", "per_unit": False},
    ]


def test_snapshot_type_def_returns_definition_unchanged_when_an_option_is_dict():
    # R-TUR-19: si alguna opcion ya es objeto, la definicion es de formato nuevo y sale igual
    definition = {"unit": "hours", "options": [{"name": "plus", "per_unit": False}, "transporte"]}
    rate_applied = {"extras": {"plus": {"value": 5, "per_unit": True}}}

    assert _snapshot_type_def(definition, rate_applied) == definition


def test_snapshot_type_def_returns_definition_unchanged_without_per_unit_extras():
    # R-TUR-19: ningun extra con la clave per_unit -> la definicion sale igual
    definition = {"unit": "hours", "options": ["plus"]}
    rate_applied = {"extras": {"plus": {"value": 5}}}

    assert _snapshot_type_def(definition, rate_applied) == definition


def test_snapshot_type_def_does_not_mutate_inputs_and_returns_a_copy():
    # R-TUR-19: la funcion devuelve una copia y no modifica definition ni rate_applied
    definition = {"unit": "hours", "options": ["plus"]}
    rate_applied = {"extras": {"plus": {"value": 5, "per_unit": True}, "transporte": {"value": 1, "per_unit": True}}}
    definition_before = copy.deepcopy(definition)
    rate_before = copy.deepcopy(rate_applied)

    result = _snapshot_type_def(definition, rate_applied)

    assert definition == definition_before
    assert rate_applied == rate_before
    assert result is not definition
    assert result["options"] is not definition["options"]


@pytest.mark.parametrize(
    "definition",
    [
        pytest.param({"unit": "hours", "options": None}, id="options-null"),
        pytest.param({"unit": "hours"}, id="options-ausentes"),
    ],
)
def test_snapshot_type_def_without_options_keeps_per_unit_extras(definition):
    # R-TUR-19: sin options el extra con per_unit True se toma de rate_applied.extras
    before = copy.deepcopy(definition)

    result = _snapshot_type_def(definition, {"extras": {"plus": {"value": 5, "per_unit": True}}})

    assert result["options"] == [{"name": "plus", "per_unit": True}]
    assert definition == before


@pytest.mark.parametrize(
    ("definition", "rate_applied"),
    [
        pytest.param({"unit": "hours", "options": ["plus"]}, {"extras": None}, id="extras-null"),
        pytest.param({"unit": "hours", "options": ["plus"]}, {}, id="extras-ausentes"),
        pytest.param({"unit": "hours", "options": ["plus"]}, None, id="rate-applied-null"),
        pytest.param({"unit": "hours", "options": ["plus"]}, "no-es-dict", id="rate-applied-no-dict"),
    ],
)
def test_snapshot_type_def_tolerates_missing_or_invalid_extras_and_rate_applied(definition, rate_applied):
    # R-TUR-19: extras o rate_applied ausentes, null o de otro tipo no lanzan error y no cambian la definicion
    assert _snapshot_type_def(definition, rate_applied) == definition


# --- Aviso de plus marcado sin importe en la tarifa (#554, R-TAR-18) ---

TIPO_IDIOMA = {"unit": "hours", "label": "Particular", "fields": [], "options": [{"name": "Idioma", "per_unit": False}]}


def _turno_idioma(marcado):
    # Turno de 10:00 a 11:00 (1 h) con el plus Idioma marcado o no
    return {
        "start_date": D1,
        "end_date": D1,
        "start_time": time(10, 0),
        "end_time": time(11, 0),
        "extra_data": {"opciones": {"Idioma": marcado}},
    }


def test_missing_extra_plus_marked_without_amount_is_reported_and_not_summed():
    # R-TAR-18: el plus marcado sin importe se reporta en missing_extras y no suma importe
    resultado = calculate_work_log(_turno_idioma(True), TIPO_IDIOMA, {"base_rate": 20, "extras": {}}, {})
    sin_plus = calculate_work_log(_turno_idioma(False), TIPO_IDIOMA, {"base_rate": 20, "extras": {}}, {})

    assert resultado["snapshot"]["missing_extras"] == ["Idioma"]
    assert resultado["net_amount"] == sin_plus["net_amount"] == 20.0
    assert resultado["gross_amount"] == sin_plus["gross_amount"]


def test_missing_extra_plus_marked_with_amount_is_summed_and_not_reported():
    # R-TAR-18: con importe en la tarifa el plus suma y no aparece en missing_extras
    resultado = calculate_work_log(
        _turno_idioma(True), TIPO_IDIOMA, {"base_rate": 20, "extras": {"Idioma": {"value": 5}}}, {}
    )

    assert "missing_extras" not in resultado["snapshot"]
    assert resultado["net_amount"] == 25.0


def test_missing_extra_plus_not_marked_without_amount_is_not_reported():
    # R-TAR-18: un plus no marcado sin importe no es un faltante
    resultado = calculate_work_log(_turno_idioma(False), TIPO_IDIOMA, {"base_rate": 20, "extras": {}}, {})

    assert "missing_extras" not in resultado["snapshot"]


@pytest.mark.parametrize(
    "extras",
    [
        pytest.param({"Idioma": {"value": None}}, id="value-null"),
        pytest.param({"Idioma": {"per_unit": False}}, id="sin-value"),
        pytest.param({"Idioma": "5"}, id="entrada-no-dict"),
    ],
)
def test_missing_extra_entry_without_numeric_value_is_reported(extras):
    # R-TAR-18: entrada no dict, sin "value" o con value None cuenta como faltante
    resultado = calculate_work_log(_turno_idioma(True), TIPO_IDIOMA, {"base_rate": 20, "extras": extras}, {})

    assert resultado["snapshot"]["missing_extras"] == ["Idioma"]
    assert resultado["net_amount"] == 20.0


def test_missing_extra_value_zero_explicit_is_not_reported():
    # R-TAR-18: value 0 explicito es una tarifa definida, no un faltante
    resultado = calculate_work_log(
        _turno_idioma(True), TIPO_IDIOMA, {"base_rate": 20, "extras": {"Idioma": {"value": 0}}}, {}
    )

    assert "missing_extras" not in resultado["snapshot"]
    assert resultado["net_amount"] == 20.0


def test_missing_extras_lists_every_missing_plus_sorted():
    # R-TAR-18: varios faltantes se listan ordenados por nombre
    tipo = {
        "unit": "hours",
        "label": "Particular",
        "options": [{"name": "Transporte", "per_unit": False}, {"name": "Idioma", "per_unit": False}],
    }
    log_data = {**_turno_idioma(True), "extra_data": {"opciones": {"Idioma": True, "Transporte": True}}}

    resultado = calculate_work_log(log_data, tipo, {"base_rate": 20, "extras": {}}, {})

    assert resultado["snapshot"]["missing_extras"] == ["Idioma", "Transporte"]
