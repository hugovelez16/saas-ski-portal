"""API v2: empresa y vistas. Autorizacion en los routers (`routers.deps`, `access_policy`); logica en casos de uso."""

from typing import Literal
from uuid import UUID

import access_policy
import models
from access_policy import PolicyError
from auth import get_verified_user
from database import get_db
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session
from src.company.application.use_cases.create_company import CreateCompanyUseCase
from src.company.application.use_cases.create_own_company import CreateOwnCompanyUseCase
from src.company.application.use_cases.delete_company import DeleteCompanyUseCase
from src.company.application.use_cases.get_company import GetCompanyUseCase
from src.company.application.use_cases.get_worklog_definition_usage import GetWorklogDefinitionUsageUseCase
from src.company.application.use_cases.list_companies import ListCompaniesUseCase
from src.company.application.use_cases.list_my_companies import ListMyCompaniesUseCase
from src.company.application.use_cases.list_user_companies import ListUserCompaniesUseCase
from src.company.application.use_cases.update_company import UpdateCompanyUseCase

from routers import deps
from routers.v2 import company_deps, own_company_schemas, schemas, worklog_definition_schemas
from routers.v2 import deps as v2_deps

router = APIRouter(tags=["v2-companies"])


@router.get("/companies")
async def list_companies(
    include: Literal["members"] | None = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=2000),
    actor: models.User = Depends(deps.require_platform_admin),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
    user_repo=Depends(v2_deps.get_user_repository),
):
    """Solo PA actuando. `include=members` anade los miembros de cada empresa."""
    items, total = await ListCompaniesUseCase(company_repo, member_repo, user_repo).execute(
        skip=skip, limit=limit, include_members=include == "members"
    )
    if include == "members":
        payload = [schemas.company_full_with_members(item) for item in items]
    else:
        payload = [schemas.company_full(item.company) for item in items]
    return {"items": [item.model_dump(mode="json") for item in payload], "total": total}


@router.post("/companies", status_code=201, response_model=schemas.CompanyFull)
async def create_company(
    body: schemas.CompanyCreateV2,
    actor: models.User = Depends(deps.require_platform_admin),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
    default_modules=Depends(company_deps.get_default_module_subscriber),
):
    company = await CreateCompanyUseCase(company_repo, audit_log, default_modules).execute(
        actor_id=str(actor.id),
        name=body.name,
        tax_config=body.tax_config.as_dict(),
        worklog_definitions=body.worklog_definitions.model_dump(mode="json"),
        settings=body.settings.model_dump(mode="json") if body.settings is not None else None,
        platform_settings=body.platform_settings.model_dump(mode="json") if body.platform_settings is not None else None,
        is_active=body.is_active,
        is_managed=body.is_managed,
    )
    return schemas.company_full(company)


@router.get("/me/companies", response_model=list[schemas.MyCompanyOut])
async def read_my_companies(
    current_user: models.User = Depends(get_verified_user),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
):
    """Selector de empresas: solo `id`, `name` y `role` (R-ACC-81).

    Usuario normal: sus membresias activas. PA en "ver como" (R-ACC-48): solo la empresa del token.
    """
    use_case = ListMyCompaniesUseCase(company_repo, member_repo)
    view_as = getattr(current_user, "view_as", None)
    active_company_id = getattr(current_user, "active_company_id", None)
    if (
        getattr(current_user, "is_platform_admin", False)
        and view_as in access_policy.VIEW_AS_ROLES
        and active_company_id
    ):
        views = await use_case.execute_view_as(company_id=str(active_company_id), role=view_as)
    else:
        views = await use_case.execute(user_id=str(current_user.id))
    return [schemas.my_company_out(view) for view in views]


@router.post("/me/companies", status_code=201, response_model=schemas.MyCompanyOut)
async def create_my_company(
    body: own_company_schemas.CompanyNameIn,
    current_user: models.User = Depends(get_verified_user),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
    user_repo=Depends(v2_deps.get_user_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    """Alta de trabajo propio (#495): solo usuarios normales; el PA, el ver como y la suplantacion reciben 403."""
    access_policy.can_create_own_company(is_platform_admin=bool(getattr(current_user, "is_platform_admin", False)))
    view = await CreateOwnCompanyUseCase(company_repo, member_repo, user_repo, audit_log).execute(
        user_id=str(current_user.id), name=body.name
    )
    return schemas.my_company_out(view)


@router.get("/users/{user_id}/companies")
async def read_user_companies(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_verified_user),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
):
    """PA actuando: todas las empresas del usuario (vista completa con su membresia). Manager: solo la del token (vista reducida)."""
    use_case = ListUserCompaniesUseCase(company_repo, member_repo)
    if deps.acting_platform_admin(current_user):
        views = await use_case.execute(user_id=str(user_id), include_inactive=True)
        return [schemas.company_full_with_membership(view).model_dump(mode="json") for view in views]
    allowed = deps.manager_company_ids(db, current_user)
    if not allowed:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)
    views = await use_case.execute(user_id=str(user_id), include_inactive=False, allowed_company_ids=allowed)
    return [schemas.company_reduced(view).model_dump(mode="json") for view in views]


@router.get("/companies/{company_id}", response_model=None)
async def read_company(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER)),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
):
    """Vista completa para el PA actuando; reducida para manager, worker y PA en "ver como"."""
    view = await GetCompanyUseCase(company_repo, member_repo).execute(
        company_id=str(company_id), user_id=str(ctx.user.id), role=ctx.role
    )
    if ctx.is_platform_admin:
        return schemas.company_full(view.company)
    return schemas.company_reduced(view)


@router.put("/companies/{company_id}", response_model=schemas.CompanyFull)
async def update_company(
    company_id: UUID,
    body: schemas.CompanyUpdateV2,
    actor: models.User = Depends(deps.require_platform_admin),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    # mode="json": valores JSON-compatibles para la columna JSONB. `reason` es solo para auditoria.
    changes = body.model_dump(exclude_unset=True, mode="json", exclude={"reason"})
    company = await UpdateCompanyUseCase(company_repo, audit_log).execute(
        actor_id=str(actor.id), company_id=str(company_id), changes=changes, reason=body.reason
    )
    return schemas.company_full(company)


@router.put("/companies/{company_id}/name", response_model=own_company_schemas.CompanyNameOut)
async def rename_company(
    company_id: UUID,
    body: own_company_schemas.CompanyNameIn,
    ctx: deps.AccessContext = Depends(company_deps.require_company_name_editor),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    """Renombrado por el PA o el worker unico de una empresa autonoma (#495). Sin otros campos de empresa."""
    company = await UpdateCompanyUseCase(company_repo, audit_log).execute(
        actor_id=str(ctx.user.id), company_id=str(company_id), changes={"name": body.name}
    )
    return own_company_schemas.CompanyNameOut(id=company.id, name=company.name)


@router.get("/companies/{company_id}/settings", response_model=schemas.CompanyManagerSettingsOut)
async def read_company_manager_settings(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    company_repo=Depends(v2_deps.get_company_repository),
    member_repo=Depends(v2_deps.get_member_repository),
):
    """Ajustes de empresa visibles para el manager de su empresa activa (R-EMP-08, R-ACC-72)."""
    view = await GetCompanyUseCase(company_repo, member_repo).execute(
        company_id=str(company_id), user_id=str(ctx.user.id), role=ctx.role
    )
    return schemas.company_manager_settings_out(view.company)


@router.put("/companies/{company_id}/settings", response_model=schemas.CompanyManagerSettingsOut)
async def update_company_manager_settings(
    company_id: UUID,
    body: schemas.CompanyManagerUpdateV2,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    """Edicion de `tax_config`, `worklog_definitions` y `settings` por el manager (R-EMP-08, R-ACC-72, R-ACC-73)."""
    changes = body.model_dump(exclude_unset=True, mode="json")
    company = await UpdateCompanyUseCase(company_repo, audit_log).execute(
        actor_id=str(ctx.user.id), company_id=str(company_id), changes=changes
    )
    return schemas.company_manager_settings_out(company)


@router.put(
    "/companies/{company_id}/worklog-definitions",
    response_model=worklog_definition_schemas.CompanyWorklogDefinitionsOut,
)
async def update_worklog_definitions(
    company_id: UUID,
    body: worklog_definition_schemas.CompanyWorklogDefinitionsIn,
    ctx: deps.AccessContext = Depends(company_deps.require_worklog_definitions_editor),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    """Tipos de turno: PA, manager y worker unico de una empresa autonoma (#466). Sin otros campos de empresa."""
    company = await UpdateCompanyUseCase(company_repo, audit_log).execute(
        actor_id=str(ctx.user.id),
        company_id=str(company_id),
        changes=body.model_dump(mode="json"),
    )
    return worklog_definition_schemas.CompanyWorklogDefinitionsOut(worklog_definitions=company.worklog_definitions or {})


@router.get(
    "/companies/{company_id}/worklog-definitions/usage",
    response_model=dict[str, schemas.WorklogDefinitionUsageOut],
)
async def read_worklog_definition_usage(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(company_deps.require_worklog_definitions_editor),
    company_repo=Depends(v2_deps.get_company_repository),
):
    """Uso de cada tipo de turno (turnos y tarifas) para habilitar borrado seguro o desactivacion (R-EMP-41)."""
    usage = await GetWorklogDefinitionUsageUseCase(company_repo).execute(company_id=str(company_id))
    return {k: schemas.WorklogDefinitionUsageOut(**v) for k, v in usage.items()}


@router.delete("/companies/{company_id}", status_code=204)
async def delete_company(
    company_id: UUID,
    actor: models.User = Depends(deps.require_platform_admin),
    company_repo=Depends(v2_deps.get_company_repository),
    audit_log=Depends(v2_deps.get_audit_log),
):
    """Borra la empresa si no tiene miembros, turnos ni suscripciones. Sin cascadas."""
    await DeleteCompanyUseCase(company_repo, audit_log).execute(actor_id=str(actor.id), company_id=str(company_id))
    return Response(status_code=204)
