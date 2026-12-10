"""Seccion Modulos y suscripciones de la API v2 de administracion (`/api/v2/admin/modules...`).

Guarda unica en la entrada del router (`deps.require_platform_admin`, R-ACC-25): ninguna ruta
interna repite comprobaciones inline de PA.

El orden de registro importa: `/modules/subscriptions` debe ir antes de `/modules/{module_id}`.
"""

from uuid import UUID

from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import module_schemas

router = APIRouter(
    prefix="/admin",
    tags=["v2-admin"],
    dependencies=[Depends(deps.require_platform_admin)],
)


@router.get("/modules", response_model=list[module_schemas.ModuleOut])
async def list_modules_admin(include_inactive: bool = True, use_case=Depends(v2_deps.get_list_modules_use_case)):
    modules = await use_case.execute(include_inactive=include_inactive)
    return [module_schemas.module_out(module) for module in modules]


@router.post("/modules", response_model=module_schemas.ModuleOut)
async def create_module_admin(
    body: module_schemas.ModuleCreateIn,
    use_case=Depends(v2_deps.get_create_module_use_case),
):
    module = await use_case.execute(
        code_name=body.code_name, name=body.name, description=body.description, is_active=body.is_active
    )
    return module_schemas.module_out(module)


@router.get("/modules/subscriptions", response_model=list[module_schemas.SubscriptionOut])
async def list_subscriptions_admin(
    company_id: UUID | None = None,
    module_id: UUID | None = None,
    use_case=Depends(v2_deps.get_list_subscriptions_use_case),
):
    views = await use_case.execute(company_id=company_id, module_id=module_id)
    return [module_schemas.subscription_out(view) for view in views]


@router.post("/modules/subscriptions", response_model=module_schemas.SubscriptionOut)
async def create_subscription_admin(
    body: module_schemas.SubscriptionCreateIn,
    use_case=Depends(v2_deps.get_create_subscription_use_case),
):
    view = await use_case.execute(
        module_id=body.module_id,
        company_id=body.company_id,
        status=body.status,
        expires_at=body.expires_at,
        notes=body.notes,
    )
    return module_schemas.subscription_out(view)


@router.put("/modules/subscriptions/{sub_id}", response_model=module_schemas.SubscriptionOut)
async def update_subscription_admin(
    sub_id: UUID,
    body: module_schemas.SubscriptionUpdateIn,
    use_case=Depends(v2_deps.get_update_subscription_use_case),
):
    view = await use_case.execute(sub_id=sub_id, changes=body.model_dump(exclude_unset=True))
    return module_schemas.subscription_out(view)


@router.get("/modules/{module_id}", response_model=module_schemas.ModuleOut)
async def get_module_admin(module_id: UUID, use_case=Depends(v2_deps.get_get_module_use_case)):
    module = await use_case.execute(module_id=module_id)
    return module_schemas.module_out(module)


@router.put("/modules/{module_id}", response_model=module_schemas.ModuleOut)
async def update_module_admin(
    module_id: UUID,
    body: module_schemas.ModuleUpdateIn,
    use_case=Depends(v2_deps.get_update_module_use_case),
):
    module = await use_case.execute(module_id=module_id, changes=body.model_dump(exclude_unset=True))
    return module_schemas.module_out(module)
