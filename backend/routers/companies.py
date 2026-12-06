import json
from datetime import date
from uuid import UUID

import crud
import schemas
from database import get_db
from fastapi import APIRouter, Depends, HTTPException
from redis_config import redis_manager
from sqlalchemy.orm import Session

from routers import deps

router = APIRouter(prefix="/companies", tags=["companies"])


@router.get("/{company_id}/dashboard-summary", response_model=schemas.DashboardSummaryResponse)
def get_company_dashboard_summary(
    company_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    db: Session = Depends(get_db),
    ctx: deps.AccessContext = Depends(deps.require_company("manager")),
):
    """
    Retorna el resumen analitico y operativo para el dashboard de gestores,
    integrando cache en Redis y agregacion optimizada.
    """
    cid = str(company_id)

    # Redis Cache Key
    cache_key = f"dashboard_summary:{cid}:{start_date or ''}:{end_date or ''}"
    # T11: un fallo de Redis o una cache ilegible nunca rompen el dashboard
    try:
        cached_data = redis_manager.get(cache_key)
        if cached_data:
            return schemas.DashboardSummaryResponse(**json.loads(cached_data))
    except Exception:
        pass

    try:
        summary = schemas.DashboardSummaryResponse(
            **crud.get_dashboard_summary(db=db, company_id=cid, start_date=start_date, end_date=end_date)
        )
        try:
            redis_manager.set(cache_key, json.dumps(summary.model_dump(mode="json", by_alias=True)), ex=300)
        except Exception:
            pass

        return summary
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
