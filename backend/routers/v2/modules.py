"""Modulos y suscripciones en la API v2 (`/api/v2/modules...`): lectura del catalogo, de los modulos de la empresa
y de sus suscripciones. La escritura vive solo en `/api/v2/admin/modules...` (R-MOD-02, R-MOD-08).
"""

from uuid import UUID

import access_policy
import auth
import models
from access_policy import PolicyError
from database import get_db
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import module_schemas

router = APIRouter(prefix="/modules", tags=["v2-modules"])


@router.get("", response_model=list[module_schemas.ModuleOut])
async def list_modules(
    include_inactive: bool = False,
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_list_modules_use_case),
):
    """Catalogo de modulos. Los inactivos solo los ve el PA actuando (R-MOD-06)."""
    show_inactive = include_inactive and deps.acting_platform_admin(current_user)
    modules = await use_case.execute(include_inactive=show_inactive)
    return [module_schemas.module_out(module) for module in modules]


def _effective_company_id(db: Session, current_user: models.User, company_id: UUID | None):
    """Empresa cuyos modulos se devuelven, o None (R-MOD-16, R-MOD-17)."""
    is_admin = deps.acting_platform_admin(current_user)

    effective_company_id = None
    if company_id and not is_admin:
        # Empresa explicita: exige acceso (membresia activa). Si esta suspendida, devuelve []
        facts = deps.load_company_facts(db, current_user, company_id)
        if not (facts.exists and facts.membership_active and not facts.is_active):
            effective_company_id = deps.authorize(
                db, current_user, company_id, min_role=access_policy.ROLE_WORKER
            ).company_id
    else:
        raw_company_id = company_id or getattr(current_user, "active_company_id", None)
        if raw_company_id:
            facts = deps.load_company_facts(db, current_user, raw_company_id)
            has_access = facts.membership_active or is_admin
            if facts.exists and facts.is_active and has_access:
                effective_company_id = facts.company_id
    return effective_company_id


@router.get("/me", response_model=list[module_schemas.ModuleOut])
async def list_my_modules(
    company_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_list_company_modules_use_case),
):
    """Modulos activos con suscripcion vigente de la empresa activa o indicada. Sin empresa, o suspendida: []."""
    effective_company_id = _effective_company_id(db, current_user, company_id)
    if not effective_company_id:
        return []
    modules = await use_case.execute(company_id=effective_company_id)
    return [module_schemas.module_out(module) for module in modules]


@router.get("/subscriptions", response_model=None)
async def list_subscriptions(
    company_id: UUID | None = None,
    module_id: UUID | None = None,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_list_subscriptions_use_case),
):
    """Suscripciones de empresa. El PA actuando ve todas; el manager solo las de su empresa activa (R-MOD-10)."""
    if deps.acting_platform_admin(current_user):
        views = await use_case.execute(company_id=company_id, module_id=module_id)
        return [module_schemas.subscription_out(view) for view in views]

    active_cid = getattr(current_user, "active_company_id", None)
    if not active_cid:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)
    ctx = deps.authorize(db, current_user, active_cid, min_role=access_policy.ROLE_MANAGER)
    views = await use_case.execute(company_id=ctx.company_id, module_id=module_id)
    return [module_schemas.subscription_manager_out(view) for view in views]
