"""Reportes de soporte de la API v2 (`/v2/support/reports`, issue #59)."""

from typing import Any

import auth
from fastapi import APIRouter, Depends, Request

from routers.v2 import deps as v2_deps
from routers.v2 import support_schemas

router = APIRouter(prefix="/support", tags=["v2-support"])


@router.post("/reports", status_code=201, response_model=support_schemas.SupportReportCreatedOut)
async def create_support_report(
    body: support_schemas.SupportReportIn,
    request: Request,
    current_user: Any = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_create_support_report_use_case),
):
    company_id = getattr(current_user, "active_company_id", None)
    user_agent = (request.headers.get("user-agent") or "")[:500] or None
    technical_detail = body.technical_detail.model_dump(exclude_none=True) if body.technical_detail else None
    report_id = await use_case.execute(
        user_id=str(current_user.id),
        reporter_email=current_user.email,
        company_id=str(company_id) if company_id else None,
        type=body.type,
        subject=body.subject,
        description=body.description,
        url=body.url,
        technical_detail=technical_detail,
        user_agent=user_agent,
    )
    return support_schemas.SupportReportCreatedOut(id=report_id)
