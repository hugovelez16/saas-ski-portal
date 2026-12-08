"""Precios de los planes comerciales, coste de adicionales y sugerencia de subida (issue #280, R-MOD-26).

Funciones puras, sin dependencias de infraestructura. Los importes son en EUR.
"""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

MADRID_TZ = ZoneInfo("Europe/Madrid")


@dataclass(frozen=True)
class PlanPricing:
    code: str
    monthly_fee: int
    included_monitors: int
    included_managers: int | None  # None = ilimitados
    extra_monitor_price: int | None  # None = no admite adicionales
    extra_manager_price: int | None
    hard_cap_monitors: int | None  # solo Roja: 50
    next_plan: str | None  # plan superior; None en Roja (remite a Pista Negra)


PLAN_PRICING: dict[str, PlanPricing] = {
    "pista_verde": PlanPricing("pista_verde", 129, 10, 1, 9, 50, None, "pista_azul"),
    "pista_azul": PlanPricing("pista_azul", 249, 25, 2, 7, 50, None, "pista_roja"),
    "pista_roja": PlanPricing("pista_roja", 399, 50, None, None, None, 50, None),
}

# Plan al que remite Pista Roja para mas de 50 monitores.
HIGHER_PLAN_CONTACT = "pista_negra"


def extra_members_cost(pricing: PlanPricing, monitors: int, managers: int) -> int:
    """Coste mensual de los adicionales: solo cuenta lo que supera los incluidos. Roja no tiene adicionales."""
    if pricing.extra_monitor_price is None and pricing.extra_manager_price is None:
        return 0
    cost = 0
    if pricing.extra_monitor_price is not None:
        cost += max(0, monitors - pricing.included_monitors) * pricing.extra_monitor_price
    if pricing.included_managers is not None and pricing.extra_manager_price is not None:
        cost += max(0, managers - pricing.included_managers) * pricing.extra_manager_price
    return cost


def total_monthly_cost(pricing: PlanPricing, monitors: int, managers: int) -> int:
    """Cuota mensual mas adicionales."""
    return pricing.monthly_fee + extra_members_cost(pricing, monitors, managers)


@dataclass(frozen=True)
class UpgradeSuggestion:
    plan: str  # plan superior sugerido
    current_total: int  # cuota actual + adicionales en el plan actual
    upgrade_total: int  # cuota superior + adicionales que quedarian alli


def suggest_plan_upgrade(plan: str, monitors: int, managers: int) -> UpgradeSuggestion | None:
    """Sugiere el plan inmediatamente superior solo si admite los recuentos y sale estrictamente mas barato."""
    current = PLAN_PRICING.get(plan)
    if current is None or current.next_plan is None:
        return None
    upper = PLAN_PRICING[current.next_plan]
    if upper.hard_cap_monitors is not None and monitors > upper.hard_cap_monitors:
        return None
    current_total = total_monthly_cost(current, monitors, managers)
    upgrade_total = total_monthly_cost(upper, monitors, managers)
    if current_total <= upgrade_total:
        return None
    return UpgradeSuggestion(plan=upper.code, current_total=current_total, upgrade_total=upgrade_total)


def current_month(now: datetime | None = None) -> date:
    """Dia 1 del mes natural en Europe/Madrid (criterio del pico mensual, R-MOD-23)."""
    reference = now if now is not None else datetime.now(MADRID_TZ)
    return reference.astimezone(MADRID_TZ).date().replace(day=1)
