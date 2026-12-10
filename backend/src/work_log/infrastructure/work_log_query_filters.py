"""
Filtros SQL comunes de turnos (#232), aplicados por las consultas de lectura.

Rango con solape: end_date >= start_date y start_date <= end_date. Con only_active_companies los turnos
sin empresa o de empresas activas; una empresa suspendida no expone sus turnos.
"""

import models
from sqlalchemy import or_
from sqlalchemy.orm import Session

from src.work_log.domain.value_objects.work_log_filter import WorkLogFilter


def apply_work_log_filter(db: Session, query, f: WorkLogFilter):
    """Anade al query de turnos las condiciones del filtro."""
    if f.only_active_companies:
        active_company_ids = db.query(models.Company.id).filter(models.Company.is_active == True)
        query = query.filter(
            or_(models.WorkLog.company_id.is_(None), models.WorkLog.company_id.in_(active_company_ids))
        )
    if f.user_id:
        query = query.filter(models.WorkLog.user_id == f.user_id)
    if f.company_id:
        query = query.filter(models.WorkLog.company_id == f.company_id)
    if f.start_date:
        query = query.filter(models.WorkLog.end_date >= f.start_date)
    if f.end_date:
        query = query.filter(models.WorkLog.start_date <= f.end_date)
    return query
