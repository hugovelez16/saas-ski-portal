"""Calculo compartido del consumo mensual para el panel de la empresa y el informe de uso (#281, R-MOD-22, R-MOD-23,
R-MOD-26).

Pico del mes en curso: max(fila guardada, miembros activos ahora) por rol; sin fila y sin activos vale 0. Pico de un
mes pasado: la fila guardada o None si no existe (nunca 0). Los importes salen solo de `plan_pricing`.
"""

from datetime import date
from typing import Any

from contracts import PlatformSettings

from src.company.domain.entities.company import Company
from src.membership.application.use_cases.plan_limits import MANAGER_ROLES
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.entities.company_monthly_usage import CompanyMonthlyUsage
from src.module.domain.entities.company_usage_panel import CompanyUsagePanel, PlanKind
from src.module.domain.plan_pricing import (
    PLAN_PRICING,
    current_month,
    extra_members_cost,
    total_monthly_cost,
)


def plan_of(company: Company) -> str | None:
    """Plan de la empresa leido de `platform_settings` (lectura tolerante); vacio equivale a sin plan."""
    return PlatformSettings.from_db(company.platform_settings).plan or None


def plan_kind_of(plan: str | None) -> PlanKind:
    """`none` sin plan; `commercial` si el plan esta en PLAN_PRICING; `custom` en cualquier otro caso."""
    if plan is None:
        return "none"
    return "commercial" if plan in PLAN_PRICING else "custom"


async def active_counts_now(member_repo: CompanyMemberRepositoryPort, company_id: Any) -> tuple[int, int]:
    """Monitores (rol worker) y responsables (ADMIN o MANAGER) con membresia activa ahora."""
    active = await member_repo.list_members_by_company(company_id, is_active=True)
    monitors = sum(1 for member in active if member.role == CompanyRole.WORKER)
    managers = sum(1 for member in active if member.role in MANAGER_ROLES)
    return monitors, managers


async def resolve_peaks(
    member_repo: CompanyMemberRepositoryPort,
    company_id: Any,
    month: date,
    stored: CompanyMonthlyUsage | None,
) -> tuple[int | None, int | None]:
    """Pico (monitores, responsables) del mes. Solo consulta miembros activos en el mes en curso."""
    if month != current_month():
        if stored is None:
            return None, None
        return stored.peak_monitors, stored.peak_managers
    active_monitors, active_managers = await active_counts_now(member_repo, company_id)
    stored_monitors = stored.peak_monitors if stored is not None else 0
    stored_managers = stored.peak_managers if stored is not None else 0
    return max(stored_monitors, active_monitors), max(stored_managers, active_managers)


def build_panel(
    month: date,
    plan: str | None,
    peak_monitors: int | None,
    peak_managers: int | None,
) -> CompanyUsagePanel:
    """Panel del mes. Solo el plan comercial calcula adicionales e importe, y solo con ambos picos conocidos."""
    kind = plan_kind_of(plan)
    if kind != "commercial":
        return CompanyUsagePanel(
            month=month,
            plan=plan,
            plan_kind=kind,
            peak_monitors=peak_monitors,
            peak_managers=peak_managers,
        )

    pricing = PLAN_PRICING[plan]
    extra_monitors = extra_managers = extra_cost = estimated_total = None
    if peak_monitors is not None and peak_managers is not None:
        extra_monitors = max(0, peak_monitors - pricing.included_monitors)
        extra_managers = (
            max(0, peak_managers - pricing.included_managers) if pricing.included_managers is not None else 0
        )
        extra_cost = extra_members_cost(pricing, peak_monitors, peak_managers)
        estimated_total = total_monthly_cost(pricing, peak_monitors, peak_managers)
    return CompanyUsagePanel(
        month=month,
        plan=plan,
        plan_kind="commercial",
        monthly_fee=pricing.monthly_fee,
        included_monitors=pricing.included_monitors,
        included_managers=pricing.included_managers,
        peak_monitors=peak_monitors,
        peak_managers=peak_managers,
        extra_monitors=extra_monitors,
        extra_managers=extra_managers,
        extra_cost=extra_cost,
        estimated_total=estimated_total,
    )
