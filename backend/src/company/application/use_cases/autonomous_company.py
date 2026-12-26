"""Piezas puras para crear empresas autonomas (R-ACC-75, R-ACC-76): sin persistencia ni auditoria.

Las usan el alta publica (`auth/register_user`) y el alta de trabajos propios por autoservicio (#495).
"""

import uuid
from typing import Any

from src.company.application.use_cases.common import DEFAULT_MEMBER_SORT_ORDER
from src.company.domain.entities.company import Company
from src.membership.domain.entities.company_member import CompanyMember, CompanyRole


def default_public_worklog_definitions() -> dict[str, dict[str, Any]]:
    """Devuelve los tres tipos de turno iniciales sin pluses para una empresa autonoma (R-ACC-76)."""
    return {
        "por_horas": {"unit": "hours", "label": "Por horas", "options": [], "is_active": True},
        "por_dias": {"unit": "days", "label": "Por dias", "options": [], "is_active": True},
        "fijo": {"unit": "fixed", "label": "Fijo", "options": [], "is_active": True},
    }


def build_autonomous_company(name: str) -> Company:
    """Empresa autonoma activa, no gestionada, con los tipos de turno por defecto."""
    return Company(
        id=str(uuid.uuid4()),
        name=name,
        tax_config={},
        worklog_definitions=default_public_worklog_definitions(),
        settings={},
        platform_settings={},
        is_active=True,
        is_managed=False,
    )


def build_sole_worker_member(*, user_id: str, company_id: str) -> CompanyMember:
    """Membresia activa de worker con la que el usuario es el unico miembro de su empresa autonoma."""
    return CompanyMember(
        user_id=user_id,
        company_id=company_id,
        role=CompanyRole.WORKER,
        is_active=True,
        sort_order=DEFAULT_MEMBER_SORT_ORDER,
        is_gross=False,
        rates_config={},
        settings={},
    )
