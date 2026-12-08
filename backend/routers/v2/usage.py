"""API v2: panel de consumo mensual de la empresa (#281, R-MOD-22, R-MOD-23, R-MOD-26).

Ruta: `GET /api/v2/companies/{company_id}/usage`. Autorizacion con `require_company(ROLE_MANAGER)`: el manager de la
empresa o el PA; manager ajeno y worker reciben 403, sin sesion 401. El calculo va en el caso de uso con
`ctx.company_id` (empresa validada), nunca con el path sin autorizar.
"""

from uuid import UUID

import access_policy
from fastapi import APIRouter, Depends

from routers import deps
from routers.v2 import usage_deps, usage_schemas

router = APIRouter(prefix="/companies", tags=["v2-usage"])


@router.get("/{company_id}/usage", response_model=usage_schemas.UsagePanelOut)
async def read_company_usage_panel(
    company_id: UUID,
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_MANAGER)),
    use_case=Depends(usage_deps.get_company_usage_panel_use_case),
):
    """Panel del mes en curso con plan, picos, adicionales e importe previsto."""
    panel = await use_case.execute(str(ctx.company_id))
    return usage_schemas.usage_panel_out(panel)
