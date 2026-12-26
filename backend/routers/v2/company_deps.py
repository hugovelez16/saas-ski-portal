"""Fabricas de dependencias de altas de empresa (issue #98): suscripciones por defecto a modulos.

Tambien la autorizacion de edicion de tipos de turno (#466), que combina la politica de acceso con el
conteo de miembros activos de la empresa.
"""

from collections.abc import Callable
from uuid import UUID

import access_policy
from access_policy import PolicyError
from auth import get_verified_user
from database import get_db
from fastapi import Depends
from src.company.application.use_cases.common import has_single_active_member
from src.module.infrastructure.default_module_subscriber import SqlAlchemyDefaultModuleSubscriber

from routers import deps
from routers.v2 import deps as v2_deps


def get_default_module_subscriber(db=Depends(get_db)) -> SqlAlchemyDefaultModuleSubscriber:
    return SqlAlchemyDefaultModuleSubscriber(db)


async def _authorize_company_editor(
    company_id: UUID,
    db,
    user,
    member_repo,
    can_edit: Callable[..., None],
) -> deps.AccessContext:
    """Exige empresa activa en el token (salvo PA) y aplica la regla `can_edit` con el conteo de miembros."""
    ctx = deps.authorize(db, user, company_id, min_role=access_policy.ROLE_WORKER)
    # Exige la empresa activa aunque el token no la lleve: no basta con pertenecer a la empresa.
    if not ctx.is_platform_admin and deps.canonical_id(getattr(user, "active_company_id", None)) != ctx.company_id:
        raise PolicyError(403, access_policy.MSG_SWITCH_COMPANY)
    single = (
        ctx.role == access_policy.ROLE_WORKER
        and not ctx.is_managed
        and await has_single_active_member(member_repo, ctx.company_id)
    )
    can_edit(role=ctx.role, is_managed=ctx.is_managed, has_single_active_member=single)
    return ctx


async def require_worklog_definitions_editor(
    company_id: UUID,
    db=Depends(get_db),
    user=Depends(get_verified_user),
    member_repo=Depends(v2_deps.get_member_repository),
) -> deps.AccessContext:
    """Permite editar tipos de turno al PA, al manager y al worker unico de una empresa autonoma (#466)."""
    return await _authorize_company_editor(
        company_id, db, user, member_repo, access_policy.can_edit_worklog_definitions
    )


async def require_company_name_editor(
    company_id: UUID,
    db=Depends(get_db),
    user=Depends(get_verified_user),
    member_repo=Depends(v2_deps.get_member_repository),
) -> deps.AccessContext:
    """Permite renombrar la empresa al PA y al worker unico de una empresa autonoma (#495)."""
    return await _authorize_company_editor(company_id, db, user, member_repo, access_policy.can_rename_company)
