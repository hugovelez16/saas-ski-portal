"""API v2: parte diario de la empresa (#232). Autorizacion con `routers.deps`; la consulta va en el caso de uso."""

from datetime import date
from uuid import UUID

import access_policy
from access_policy import PolicyError
from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from routers import deps
from routers.v2 import work_log_read_deps as read_deps
from routers.v2 import work_log_read_schemas as read_schemas

router = APIRouter(prefix="/companies", tags=["v2-work-logs"])


@router.get(
    "/{company_id}/daily-report",
    response_model=None,
    responses={200: {"model": read_schemas.DailyReportFullOut | read_schemas.DailyReportWorkerOut}},
)
async def read_daily_report(
    company_id: UUID,
    day: date | None = Query(None, alias="date"),
    ctx: deps.AccessContext = Depends(deps.require_company(access_policy.ROLE_WORKER, module="worker_daily_report")),
    use_case=Depends(read_deps.get_daily_report_use_case),
):
    """
    Parte diario de la empresa: miembros activos y turnos del dia de toda la empresa.
    Manager y platform admin reciben importes; el worker (incluido el PA en "ver como" worker) recibe
    un esquema distinto en el que las claves de importe no existen [P-14].
    """
    day = day or date.today()
    if ctx.company is None:
        raise PolicyError(403, access_policy.MSG_NO_ACCESS)

    report = await use_case.execute(ctx.company_id, day)
    datos = {
        "company_id": report.company_id,
        "date": report.date,
        "members": [read_schemas.DailyReportMemberOut.model_validate(m) for m in report.members],
        "work_types": report.work_types,
    }
    if ctx.role in (access_policy.ROLE_MANAGER, access_policy.ROLE_PLATFORM_ADMIN):
        body = read_schemas.DailyReportFullOut(
            **datos, logs=[read_schemas.DailyReportLogFullOut.model_validate(log) for log in report.logs]
        )
    else:
        body = read_schemas.DailyReportWorkerOut(
            **datos, logs=[read_schemas.DailyReportLogWorkerOut.model_validate(log) for log in report.logs]
        )
    return JSONResponse(content=body.model_dump(mode="json"))
