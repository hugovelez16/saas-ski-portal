"""Evaluacion de limites del plan sobre miembros activos (R-MEM-24, R-MOD-22, R-MOD-23, R-MOD-26, issue #280).

Tres regimenes segun el plan de la empresa:
- Verde y Azul (comerciales con adicionales): no bloquean al superar los incluidos; exigen confirmacion del coste
  (`PlanLimitConfirmationRequired`, 409 con `plan_limit`). Al aceptar una invitacion no bloquean (`soft_limits=False`).
- Pista Roja: tope duro de 50 monitores activos (`PlanHardLimitExceeded`), con o sin confirmacion.
- Plan personalizado (o sin plan): bloqueo duro si la empresa tiene `limits` definidos.
"""

from dataclasses import dataclass
from datetime import date
from typing import Any

from audit import AuditAction
from contracts import PlatformSettings

from src.company.domain.entities.company import Company
from src.membership.domain.entities.company_member import CompanyRole
from src.membership.domain.ports.company_member_repository_port import CompanyMemberRepositoryPort
from src.module.domain.plan_pricing import (
    HIGHER_PLAN_CONTACT,
    PLAN_PRICING,
    UpgradeSuggestion,
    current_month,
    extra_members_cost,
    suggest_plan_upgrade,
)
from src.module.domain.ports.company_monthly_usage_repository_port import CompanyMonthlyUsageRepositoryPort
from src.shared.domain.domain_exceptions import ConflictException, PlanHardLimitExceeded, PlanLimitConfirmationRequired

OVER_LIMIT_CODE = "plan_limit_confirmation_required"
HARD_LIMIT_CODE = "plan_hard_limit"
PLAN_ROJA = "pista_roja"
MANAGER_ROLES = (CompanyRole.ADMIN, CompanyRole.MANAGER)

MSG_MONITOR_LIMIT = "La empresa ha alcanzado el limite de monitores de su plan"
MSG_MANAGER_LIMIT = "La empresa ha alcanzado el limite de responsables de su plan"
MSG_ROJA_HARD_LIMIT = "Pista Roja admite como maximo 50 monitores activos a la vez. Para mas, consulta Pista Negra"


@dataclass(frozen=True)
class OverLimitInfo:
    """Sobrecoste de un Verde/Azul al superar los incluidos del rol objetivo (R-MOD-22, R-MOD-26)."""

    plan: str
    role: str  # "worker" | "manager"
    included: int
    projected_count: int  # recuento del rol objetivo con invitaciones pendientes
    extra_members: int
    unit_price: int
    extra_cost: int
    monthly_total: int
    projected_peak_monitors: int
    projected_peak_managers: int
    pending_invitations: int
    upgrade_suggestion: UpgradeSuggestion | None

    def to_dict(self) -> dict[str, Any]:
        suggestion = None
        if self.upgrade_suggestion is not None:
            suggestion = {
                "plan": self.upgrade_suggestion.plan,
                "current_total": self.upgrade_suggestion.current_total,
                "upgrade_total": self.upgrade_suggestion.upgrade_total,
            }
        return {
            "plan": self.plan,
            "role": self.role,
            "included": self.included,
            "projected_count": self.projected_count,
            "extra_members": self.extra_members,
            "unit_price": self.unit_price,
            "extra_cost": self.extra_cost,
            "monthly_total": self.monthly_total,
            "projected_peak_monitors": self.projected_peak_monitors,
            "projected_peak_managers": self.projected_peak_managers,
            "pending_invitations": self.pending_invitations,
            "upgrade_suggestion": suggestion,
        }


@dataclass(frozen=True)
class PlanLimitCheck:
    """Recuentos activos tras la operacion (sin pendientes), para subir el pico, y el sobrecoste confirmado si lo hay."""

    projected_monitors: int
    projected_managers: int
    over_limit: OverLimitInfo | None = None


async def evaluate_member_addition(
    company: Company,
    member_repo: CompanyMemberRepositoryPort,
    *,
    target_role: CompanyRole,
    confirm_over_limit: bool = False,
    soft_limits: bool = True,
    pending_invitations: int = 0,
    usage_repo: CompanyMonthlyUsageRepositoryPort | None = None,
    month: date | None = None,
    replaces_role: CompanyRole | None = None,
) -> PlanLimitCheck:
    """Evalua si el miembro puede ocupar `target_role` y devuelve los recuentos proyectados.

    `replaces_role` es el rol que el miembro deja al cambiar de rol (miembro activo que pasa a `target_role`).
    `soft_limits=False` (aceptar invitacion, reenviar) solo aplica los topes duros.
    """
    settings = PlatformSettings.from_db(company.platform_settings)
    active = await member_repo.list_members_by_company(company.id, is_active=True)
    workers_now = sum(1 for member in active if member.role == CompanyRole.WORKER)
    managers_now = sum(1 for member in active if member.role in MANAGER_ROLES)

    target_is_worker = target_role == CompanyRole.WORKER
    target_is_manager = target_role in MANAGER_ROLES
    workers_after = workers_now - (1 if replaces_role == CompanyRole.WORKER else 0) + (1 if target_is_worker else 0)
    managers_after = managers_now - (1 if replaces_role in MANAGER_ROLES else 0) + (1 if target_is_manager else 0)

    plan = settings.plan
    pricing = PLAN_PRICING.get(plan) if plan else None

    if pricing is not None and pricing.hard_cap_monitors is not None:
        # Pista Roja: tope duro de monitores; responsables ilimitados; sin adicionales
        cap = pricing.hard_cap_monitors
        if target_is_worker and workers_after > cap:
            payload = {"code": HARD_LIMIT_CODE, "plan": plan, "limit": cap, "contact_plan": HIGHER_PLAN_CONTACT}
            raise PlanHardLimitExceeded(MSG_ROJA_HARD_LIMIT, payload=payload)
        return PlanLimitCheck(projected_monitors=workers_after, projected_managers=managers_after)

    if pricing is not None:
        # Verde o Azul: adicionales con confirmacion; al aceptar invitacion no bloquean
        projected_monitors, projected_managers = workers_after, managers_after
        if not soft_limits:
            return PlanLimitCheck(projected_monitors=projected_monitors, projected_managers=projected_managers)

        pending = pending_invitations if target_is_worker else 0
        monitors_cost = workers_after + pending
        managers_cost = managers_after
        if target_is_worker:
            role, included, count = "worker", pricing.included_monitors, monitors_cost
            unit_price = pricing.extra_monitor_price or 0
        elif target_is_manager:
            role, included, count = "manager", pricing.included_managers or 0, managers_cost
            unit_price = pricing.extra_manager_price or 0
        else:
            return PlanLimitCheck(projected_monitors=projected_monitors, projected_managers=projected_managers)

        if count <= included:
            return PlanLimitCheck(projected_monitors=projected_monitors, projected_managers=projected_managers)

        stored = await usage_repo.get(company.id, month or current_month()) if usage_repo is not None else None
        peak_monitors = stored.peak_monitors if stored is not None else 0
        peak_managers = stored.peak_managers if stored is not None else 0
        extra_cost = extra_members_cost(pricing, max(peak_monitors, monitors_cost), max(peak_managers, managers_cost))
        noun, singular = ("monitores", "monitor") if target_is_worker else ("responsables", "responsable")
        info = OverLimitInfo(
            plan=plan,
            role=role,
            included=included,
            projected_count=count,
            extra_members=count - included,
            unit_price=unit_price,
            extra_cost=extra_cost,
            monthly_total=pricing.monthly_fee + extra_cost,
            projected_peak_monitors=max(peak_monitors, projected_monitors),
            projected_peak_managers=max(peak_managers, projected_managers),
            pending_invitations=pending,
            upgrade_suggestion=suggest_plan_upgrade(plan, monitors_cost, managers_cost),
        )
        if not confirm_over_limit:
            message = (
                f"Superas los {included} {noun} de tu plan. "
                f"Este mes se cobrara {unit_price} EUR por cada {singular} adicional"
            )
            raise PlanLimitConfirmationRequired(message, payload={"code": OVER_LIMIT_CODE, **info.to_dict()})
        return PlanLimitCheck(
            projected_monitors=projected_monitors,
            projected_managers=projected_managers,
            over_limit=info,
        )

    # Plan personalizado o sin plan: bloqueo duro si la empresa tiene limites definidos
    limits = settings.limits
    if target_is_worker and limits.max_monitors is not None and workers_after > limits.max_monitors:
        raise ConflictException(MSG_MONITOR_LIMIT)
    if target_is_manager and limits.max_managers is not None and managers_after > limits.max_managers:
        raise ConflictException(MSG_MANAGER_LIMIT)
    return PlanLimitCheck(projected_monitors=workers_after, projected_managers=managers_after)


async def record_over_limit(
    audit_log: Any,
    check: PlanLimitCheck,
    *,
    actor_id: Any,
    company_id: Any,
    target_user_id: Any | None,
    reason: str,
) -> None:
    """Audita `member.over_limit_confirmed` si la operacion confirmo un sobrecoste (no hace nada si no lo hubo)."""
    if check.over_limit is None:
        return
    await audit_log.record(
        action=AuditAction.MEMBER_OVER_LIMIT_CONFIRMED,
        actor_id=actor_id,
        company_id=company_id,
        target_user_id=target_user_id,
        new_value=check.over_limit.to_dict(),
        reason=reason,
    )


async def raise_monthly_peak(
    usage_repo: CompanyMonthlyUsageRepositoryPort | None,
    company_id: Any,
    check: PlanLimitCheck,
    *,
    month: date | None = None,
) -> None:
    """Sube el pico del mes con los recuentos proyectados. Sin commit: va en la transaccion del miembro."""
    if usage_repo is None:
        return
    await usage_repo.raise_peak(
        company_id,
        month or current_month(),
        monitors=check.projected_monitors,
        managers=check.projected_managers,
    )
