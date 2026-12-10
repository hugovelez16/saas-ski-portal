"""Pruebas puras de precios de plan y sugerencia de subida (#280, R-MOD-26).

Funcion pura: sin BD ni fixtures. Los importes son los del apartado 2 de la especificacion tecnica:
cuota mensual, adicionales por monitor/responsable y tope duro de Pista Roja (50 monitores).
"""

import pytest
from src.module.domain.plan_pricing import (
    HIGHER_PLAN_CONTACT,
    PLAN_PRICING,
    UpgradeSuggestion,
    extra_members_cost,
    suggest_plan_upgrade,
    total_monthly_cost,
)


def test_tabla_de_precios_coincide_con_la_especificacion():
    """#280 (R-MOD-26): cuotas 129/249/399 EUR, incluidos 10/1, 25/2 y 50/ilimitados; Roja sin adicionales."""
    verde = PLAN_PRICING["pista_verde"]
    azul = PLAN_PRICING["pista_azul"]
    roja = PLAN_PRICING["pista_roja"]

    assert (verde.monthly_fee, verde.included_monitors, verde.included_managers) == (129, 10, 1)
    assert (azul.monthly_fee, azul.included_monitors, azul.included_managers) == (249, 25, 2)
    assert (roja.monthly_fee, roja.included_monitors, roja.included_managers) == (399, 50, None)
    assert (verde.extra_monitor_price, verde.extra_manager_price) == (9, 50)
    assert (azul.extra_monitor_price, azul.extra_manager_price) == (7, 50)
    assert (roja.extra_monitor_price, roja.extra_manager_price) == (None, None)
    assert roja.hard_cap_monitors == 50
    assert roja.next_plan is None
    assert verde.next_plan == "pista_azul"
    assert azul.next_plan == "pista_roja"
    assert HIGHER_PLAN_CONTACT == "pista_negra"


def test_adicionales_cuentan_solo_lo_que_supera_los_incluidos():
    """#280 (R-MOD-26): coste de adicionales = (monitores - incluidos) * precio + (responsables - incluidos) * precio."""
    verde = PLAN_PRICING["pista_verde"]

    assert extra_members_cost(verde, 10, 1) == 0
    assert extra_members_cost(verde, 30, 1) == 180  # 20 * 9
    assert extra_members_cost(verde, 10, 4) == 150  # 3 * 50
    assert extra_members_cost(verde, 5, 0) == 0  # por debajo de los incluidos no hay descuento


def test_roja_no_tiene_adicionales():
    """#280 (R-MOD-26): Pista Roja no admite miembros adicionales: el coste extra es 0."""
    roja = PLAN_PRICING["pista_roja"]

    assert extra_members_cost(roja, 60, 5) == 0
    assert total_monthly_cost(roja, 50, 7) == 399


def test_coste_mensual_total_es_cuota_mas_adicionales():
    """#280 (R-MOD-26): total = cuota mensual + adicionales."""
    assert total_monthly_cost(PLAN_PRICING["pista_verde"], 30, 1) == 309  # 129 + 180
    assert total_monthly_cost(PLAN_PRICING["pista_azul"], 47, 2) == 403  # 249 + 154


@pytest.mark.parametrize(
    ("plan", "monitors", "managers", "expected_plan", "current_total", "upgrade_total"),
    [
        # Ejemplos del apartado 2: Verde 30 monitores 1 resp -> 309 frente a Azul 284
        ("pista_verde", 30, 1, "pista_azul", 309, 284),
        # Verde 20 monitores 3 resp -> 319 frente a Azul 299
        ("pista_verde", 20, 3, "pista_azul", 319, 299),
        # Azul 47 monitores -> 403 frente a Roja 399
        ("pista_azul", 47, 2, "pista_roja", 403, 399),
        # Azul 50 monitores (justo el tope de Roja): 424 frente a 399
        ("pista_azul", 50, 2, "pista_roja", 424, 399),
    ],
)
def test_sugiere_plan_superior_cuando_sale_mas_barato(
    plan, monitors, managers, expected_plan, current_total, upgrade_total
):
    """#280 (R-MOD-26): sugiere el plan inmediatamente superior si su coste total es estrictamente menor."""
    suggestion = suggest_plan_upgrade(plan, monitors, managers)

    assert isinstance(suggestion, UpgradeSuggestion)
    assert suggestion.plan == expected_plan
    assert suggestion.current_total == current_total
    assert suggestion.upgrade_total == upgrade_total


@pytest.mark.parametrize(
    ("plan", "monitors", "managers"),
    [
        # Verde 12 monitores 1 resp: 147 frente a Azul 249
        ("pista_verde", 12, 1),
        # Verde 10 monitores 4 resp: 279 frente a Azul 349
        ("pista_verde", 10, 4),
        # Azul 40 monitores 2 resp: 354 frente a Roja 399
        ("pista_azul", 40, 2),
        # Azul 46 monitores: 396 frente a Roja 399 (no es estrictamente mas barato)
        ("pista_azul", 46, 2),
        # Azul 60 monitores: Roja no admite mas de 50 monitores
        ("pista_azul", 60, 2),
    ],
)
def test_no_sugiere_si_el_plan_superior_no_es_mas_barato_o_no_admite_los_recuentos(plan, monitors, managers):
    """#280 (R-MOD-26): sin sugerencia si el plan superior no sale mas barato o no admite el recuento."""
    assert suggest_plan_upgrade(plan, monitors, managers) is None


def test_roja_y_planes_desconocidos_no_tienen_sugerencia():
    """#280 (R-MOD-26): Pista Roja remite a Pista Negra (sin sugerencia) y un plan desconocido tampoco sugiere."""
    assert suggest_plan_upgrade("pista_roja", 60, 5) is None
    assert suggest_plan_upgrade("a medida", 60, 5) is None
    assert suggest_plan_upgrade("personalizado", 30, 1) is None
