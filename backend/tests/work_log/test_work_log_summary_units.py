"""
Resumen de turnos por unidad (#339): total_hours solo de unidad hours, total_days, fixed_count,
unique_days con turnos de unidad days y by_type[i].unit.

Tests puros del builder con SummaryRows construido a mano (sin base de datos ni Redis).
Unidad de cada turno: definitions[type]["unit"], por defecto "hours" (docs/dominio/turno.md, #339).
Reglas: R-TUR-25 (totales calculados por el servidor sobre el rango completo, bruto y neto),
R-TUR-29 (importe bruto y neto siempre presentes) y R-TAR-30 (neto del periodo agrupado en el servidor).
"""

from datetime import date

from src.work_log.domain.services.work_log_summary_builder import build_work_log_summary
from src.work_log.domain.value_objects.work_log_read_models import SummaryRows

START = date(2026, 5, 1)
END = date(2026, 5, 31)

DEFS_MIXTA = {
    "por_horas": {"unit": "hours", "label": "Por horas", "options": [], "is_active": True},
    "por_dias": {"unit": "days", "label": "Por dias", "options": [], "is_active": True},
    "fijo": {"unit": "fixed", "label": "Fijo", "options": [], "is_active": True},
}


def _rows(unit_items, definitions, *, by_type=None, net_items=None, gross=0.0):
    """Construye SummaryRows con totales en bruto (como la consulta SQL: suma de todas las unidades)."""
    total_duration = sum(item[3] for item in unit_items)
    return SummaryRows(
        totals=(len(unit_items), total_duration, 0.0, gross, 0, 1),
        by_type=by_type or [],
        by_day=[],
        by_user=[],
        net_items=net_items or [],
        unit_items=list(unit_items),
        definitions=definitions,
    )


def _summary(unit_items, definitions, **kwargs):
    return build_work_log_summary(_rows(unit_items, definitions, **kwargs), START, END)


def test_empresa_solo_horas_suma_total_hours_y_no_cuenta_dias_ni_fijos():
    # #339 contrato: empresa solo hours -> total_hours es la suma de duration; total_days y fixed_count a 0
    defs = {"por_horas": DEFS_MIXTA["por_horas"]}
    items = [
        ("por_horas", date(2026, 5, 4), date(2026, 5, 4), 2.0),
        ("por_horas", date(2026, 5, 5), date(2026, 5, 5), 3.5),
    ]

    totals = _summary(items, defs)["totals"]

    assert totals["total_hours"] == 5.5
    assert totals["total_days"] == 0
    assert totals["fixed_count"] == 0
    assert totals["unique_days"] == 2


def test_solo_dias_turno_de_tres_dias_cuenta_total_days_y_tres_dias_unicos():
    # #339 contrato: turno de unidad days de 3 dias -> total_days=3, total_hours=0, unique_days=3
    defs = {"por_dias": DEFS_MIXTA["por_dias"]}
    items = [("por_dias", date(2026, 5, 10), date(2026, 5, 12), 3.0)]

    totals = _summary(items, defs)["totals"]

    assert totals["total_days"] == 3.0
    assert totals["total_hours"] == 0
    assert totals["unique_days"] == 3


def test_solo_fijos_cuenta_fixed_count_y_no_suma_horas():
    # #339 contrato: fixed_count = numero de turnos fixed; la duration de un fijo no entra en total_hours
    defs = {"fijo": DEFS_MIXTA["fijo"]}
    items = [
        ("fijo", date(2026, 5, 2), date(2026, 5, 2), 8.0),
        ("fijo", date(2026, 5, 3), date(2026, 5, 3), 8.0),
    ]

    totals = _summary(items, defs)["totals"]

    assert totals["fixed_count"] == 2
    assert totals["total_hours"] == 0
    assert totals["unique_days"] == 2


def test_mezcla_de_las_tres_unidades_no_suma_unidades_distintas_en_total_hours():
    # #339 contrato: total_hours solo suma turnos hours; days y fixed van a sus totales propios
    items = [
        ("por_horas", date(2026, 5, 4), date(2026, 5, 4), 2.0),
        ("por_dias", date(2026, 5, 10), date(2026, 5, 12), 3.0),
        ("fijo", date(2026, 5, 20), date(2026, 5, 20), 8.0),
    ]

    totals = _summary(items, DEFS_MIXTA)["totals"]

    assert totals["total_hours"] == 2.0
    assert totals["total_days"] == 3.0
    assert totals["fixed_count"] == 1
    assert totals["logs_count"] == 3


def test_turno_days_que_sale_del_rango_del_resumen_se_acota_en_unique_days():
    # #339 contrato: unique_days de un turno days se acota a [start_date, end_date] del resumen.
    # Turno 2026-04-29..2026-05-02 con rango 2026-05-01..2026-05-31 -> solo 1 y 2 de mayo.
    defs = {"por_dias": DEFS_MIXTA["por_dias"]}
    items = [("por_dias", date(2026, 4, 29), date(2026, 5, 2), 4.0)]

    totals = _summary(items, defs)["totals"]

    assert totals["unique_days"] == 2


def test_solape_de_dias_entre_turno_days_y_hours_no_duplica_el_dia():
    # R-TUR-23 (solapes permitidos) + #339: el dia 3 aparece en un turno days y en uno hours -> cuenta una vez
    items = [
        ("por_dias", date(2026, 5, 2), date(2026, 5, 4), 3.0),  # dias 2, 3 y 4
        ("por_horas", date(2026, 5, 3), date(2026, 5, 3), 2.0),  # dia 3
    ]

    totals = _summary(items, DEFS_MIXTA)["totals"]

    assert totals["unique_days"] == 3


def test_tipo_sin_definicion_cuenta_como_horas():
    # #339 contrato: definitions.get(type, {}).get("unit", "hours"); un tipo sin definicion es hours
    defs = {"por_horas": DEFS_MIXTA["por_horas"]}
    items = [("tipo_retirado", date(2026, 5, 6), date(2026, 5, 6), 4.0)]
    by_type = [("tipo_retirado", 1, 4.0, 0.0, 0.0)]

    summary = _summary(items, defs, by_type=by_type)

    assert summary["totals"]["total_hours"] == 4.0
    assert summary["totals"]["total_days"] == 0
    assert summary["by_type"][0]["unit"] == "hours"


def test_by_type_expone_la_unidad_de_cada_tipo():
    # #339 contrato: by_type[i] gana unit (str) segun la definicion del tipo
    items = [
        ("por_horas", date(2026, 5, 4), date(2026, 5, 4), 2.0),
        ("por_dias", date(2026, 5, 10), date(2026, 5, 12), 3.0),
        ("fijo", date(2026, 5, 20), date(2026, 5, 20), 8.0),
    ]
    by_type = [
        ("por_horas", 1, 2.0, 0.0, 0.0),
        ("por_dias", 1, 3.0, 0.0, 0.0),
        ("fijo", 1, 8.0, 0.0, 0.0),
    ]

    result = _summary(items, DEFS_MIXTA, by_type=by_type)

    units = {entry["type"]: entry["unit"] for entry in result["by_type"]}
    assert units == {"por_horas": "hours", "por_dias": "days", "fijo": "fixed"}


def test_importes_bruto_y_neto_presentes_en_totals():
    # R-TAR-27: total_gross es la suma de gross y total_net la suma de net (sin snapshot de impuestos);
    # las claves de importe siguen presentes junto a las nuevas claves de unidad.
    items = [
        ("por_horas", date(2026, 5, 4), date(2026, 5, 4), 2.0),
        ("por_dias", date(2026, 5, 10), date(2026, 5, 11), 2.0),
    ]
    net_items = [
        ("u1", "por_horas", date(2026, 5, 4), 50.0, 40.0, None),
        ("u1", "por_dias", date(2026, 5, 10), 60.0, 45.0, None),
    ]

    totals = _summary(items, DEFS_MIXTA, net_items=net_items, gross=110.0)["totals"]

    assert totals["total_gross"] == 110.0
    assert totals["total_net"] == 85.0
    assert totals["total_days"] == 2.0
    assert totals["total_hours"] == 2.0
    for clave in ("logs_count", "total_hours", "total_net", "total_gross", "unique_days", "active_users"):
        assert clave in totals
