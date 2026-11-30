"""
CRUD Operations Module.

This module contains functions to interact with the database using the SQLAlchemy session.
It abstracts the database queries for creating, reading, updating, and deleting records.
"""

import json
import uuid
from datetime import date
from datetime import datetime as _dt
from decimal import Decimal
from typing import Any

import models
from contracts import compute_grouped_net_total
from redis_config import logger, redis_manager
from sqlalchemy import distinct, func, or_
from sqlalchemy.orm import Session, joinedload
from src.work_log.domain.value_objects.money import round_cents as _round_cents
from src.work_log.domain.value_objects.money import safe_decimal as _safe_decimal
from src.work_log.infrastructure.dashboard_cache import RedisDashboardCache


def get_user_by_email(db: Session, email: str):  # se retira en #198
    """
    Retrieves a user from the database by their email address.

    Args:
        db (Session): The database session.
        email (str): The email address of the user to retrieve.

    Returns:
        models.User: The user object if found, otherwise None.
    """
    normalized = email.strip().lower()
    return db.query(models.User).filter(func.lower(models.User.email) == normalized).first()


def get_user(db: Session, user_id: str):  # se retira en #198
    return db.query(models.User).filter(models.User.id == user_id).first()


def _filter_work_logs(
    db: Session,
    query,
    *,
    user_id: str = None,
    company_id: str = None,
    start_date: date = None,
    end_date: date = None,
    only_active_companies: bool = False,
):
    """Filtros comunes de turnos (listado, conteo y agregados). Rango con solape: end >= start y start <= end."""
    if only_active_companies:
        # Turnos sin empresa o de empresas activas (una empresa suspendida no expone sus turnos)
        active_company_ids = db.query(models.Company.id).filter(models.Company.is_active == True)
        query = query.filter(
            or_(models.WorkLog.company_id.is_(None), models.WorkLog.company_id.in_(active_company_ids))
        )
    if user_id:
        query = query.filter(models.WorkLog.user_id == user_id)
    if company_id:
        query = query.filter(models.WorkLog.company_id == company_id)

    if start_date:
        query = query.filter(models.WorkLog.end_date >= start_date)

    if end_date:
        query = query.filter(models.WorkLog.start_date <= end_date)
    return query


def get_daily_report_logs(db: Session, company_id: str, day: date):
    """Turnos de la empresa que cubren el dia (incluye los que cruzan medianoche), sin paginar."""
    query = _filter_work_logs(
        db, db.query(models.WorkLog), company_id=company_id, start_date=day, end_date=day
    )
    return query.order_by(models.WorkLog.start_time.asc(), models.WorkLog.id.asc()).all()


def get_work_logs(
    db: Session,
    skip: int = 0,
    limit: int = 100,
    user_id: str = None,
    company_id: str = None,
    start_date: date = None,
    end_date: date = None,
    only_active_companies: bool = False,
):
    query = _filter_work_logs(
        db,
        db.query(models.WorkLog),
        user_id=user_id,
        company_id=company_id,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=only_active_companies,
    )

    return (
        query.order_by(models.WorkLog.start_date.desc(), models.WorkLog.start_time.desc(), models.WorkLog.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


def count_work_logs(
    db: Session,
    *,
    user_id: str = None,
    company_id: str = None,
    start_date: date = None,
    end_date: date = None,
    only_active_companies: bool = False,
) -> int:
    """Total de turnos que cumplen los mismos filtros que get_work_logs (sin paginar)."""
    query = _filter_work_logs(
        db,
        db.query(func.count(models.WorkLog.id)),
        user_id=user_id,
        company_id=company_id,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=only_active_companies,
    )
    return int(query.scalar() or 0)


WORK_LOG_SUMMARY_CACHE_TTL = 300


def _work_log_summary_cache_key(company_id: str, user_id: str | None, start_date: date, end_date: date) -> str:
    # Prefijo dashboard_summary:{company_id}: para que invalidate_dashboard_summary lo borre al escribir turnos.
    return f"dashboard_summary:{company_id}:wls:{user_id or '-'}:{start_date.isoformat()}:{end_date.isoformat()}"


def get_work_log_summary(
    db: Session,
    *,
    company_id: str | None,
    user_id: str | None,
    start_date: date,
    end_date: date,
    only_active_companies: bool = False,
) -> dict:
    """
    Agregados de turnos en el rango (totales, por tipo, por dia y por usuario).
    Toda la agregacion se hace en SQL. Con company_id se usa cache Redis de 300 s.
    Devuelve tipos JSON-compatibles (fechas en ISO, UUID en str, numeros en float/int).
    """
    cache_key = None
    if company_id:
        cache_key = _work_log_summary_cache_key(str(company_id), str(user_id) if user_id else None, start_date, end_date)
        try:
            cached = redis_manager.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception as e:
            logger.error(f"Error leyendo cache de resumen de turnos: {e}")

    summary = _compute_work_log_summary(
        db,
        company_id=company_id,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        only_active_companies=only_active_companies,
    )

    if cache_key:
        try:
            redis_manager.set(cache_key, json.dumps(summary), ex=WORK_LOG_SUMMARY_CACHE_TTL)
        except Exception as e:
            logger.error(f"Error guardando cache de resumen de turnos: {e}")
    return summary


def _compute_work_log_summary(
    db: Session,
    *,
    company_id: str | None,
    user_id: str | None,
    start_date: date,
    end_date: date,
    only_active_companies: bool,
) -> dict:
    def _filtered(query):
        return _filter_work_logs(
            db,
            query,
            user_id=user_id,
            company_id=company_id,
            start_date=start_date,
            end_date=end_date,
            only_active_companies=only_active_companies,
        )

    logs = models.WorkLog
    sum_hours = func.sum(logs.duration)
    sum_net = func.sum(logs.net_amount)
    sum_gross = func.sum(logs.gross_amount)

    total_row = _filtered(
        db.query(
            func.count(logs.id),
            sum_hours,
            sum_net,
            sum_gross,
            func.count(distinct(logs.start_date)),
            func.count(distinct(logs.user_id)),
        ).select_from(logs)
    ).one()

    type_rows = (
        _filtered(db.query(logs.type, func.count(logs.id), sum_hours, sum_net, sum_gross).select_from(logs))
        .group_by(logs.type)
        .order_by(logs.type)
        .all()
    )

    day_rows = (
        _filtered(db.query(logs.start_date, func.count(logs.id), sum_hours, sum_net, sum_gross).select_from(logs))
        .group_by(logs.start_date)
        .order_by(logs.start_date)
        .all()
    )

    user_rows = (
        _filtered(
            db.query(
                logs.user_id,
                models.User.first_name,
                models.User.last_name,
                models.User.email,
                func.count(logs.id),
                sum_hours,
                sum_net,
                sum_gross,
                func.count(distinct(logs.start_date)),
            )
            .select_from(logs)
            .outerjoin(models.User, models.User.id == logs.user_id)
        )
        .group_by(logs.user_id, models.User.first_name, models.User.last_name, models.User.email)
        .order_by(models.User.last_name, models.User.first_name, logs.user_id)
        .all()
    )

    net_rows = _filtered(
        db.query(
            logs.user_id,
            logs.type,
            logs.start_date,
            logs.gross_amount,
            logs.net_amount,
            logs.calculation_snapshot,
        ).select_from(logs)
    ).all()

    all_items: list[tuple[Any, Any, Any, Any]] = []
    by_type_items: dict[str, list[tuple[Any, Any, Any, Any]]] = {}
    by_day_items: dict[date, list[tuple[Any, Any, Any, Any]]] = {}
    by_user_items: dict[Any, list[tuple[Any, Any, Any, Any]]] = {}
    for nrow in net_rows:
        item = (nrow[0], nrow[3], nrow[4], nrow[5])
        all_items.append(item)
        by_type_items.setdefault(nrow[1], []).append(item)
        by_day_items.setdefault(nrow[2], []).append(item)
        by_user_items.setdefault(nrow[0], []).append(item)

    return {
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "totals": {
            "logs_count": int(total_row[0] or 0),
            "total_hours": float(total_row[1] or 0),
            "total_net": float(compute_grouped_net_total(all_items)),
            "total_gross": float(total_row[3] or 0),
            "unique_days": int(total_row[4] or 0),
            "active_users": int(total_row[5] or 0),
        },
        "by_type": [
            {
                "type": row[0],
                "logs_count": int(row[1] or 0),
                "hours": float(row[2] or 0),
                "net": float(compute_grouped_net_total(by_type_items.get(row[0], []))),
                "gross": float(row[4] or 0),
            }
            for row in type_rows
        ],
        "by_day": [
            {
                "date": row[0].isoformat(),
                "logs_count": int(row[1] or 0),
                "hours": float(row[2] or 0),
                "net": float(compute_grouped_net_total(by_day_items.get(row[0], []))),
                "gross": float(row[4] or 0),
            }
            for row in day_rows
        ],
        "by_user": [
            {
                "user_id": str(row[0]),
                "first_name": row[1],
                "last_name": row[2],
                "email": row[3],
                "logs_count": int(row[4] or 0),
                "hours": float(row[5] or 0),
                "net": float(compute_grouped_net_total(by_user_items.get(row[0], []))),
                "gross": float(row[7] or 0),
                "unique_days": int(row[8] or 0),
            }
            for row in user_rows
        ],
    }


# UserDevice management removed. Sessions are now managed via UserSession in auth.py


def get_company(db: Session, company_id: Any):
    try:
        cid = uuid.UUID(str(company_id)) if not isinstance(company_id, uuid.UUID) else company_id
    except (ValueError, TypeError, AttributeError):
        return None
    return db.query(models.Company).filter(models.Company.id == cid).first()


def invalidate_dashboard_summary(company_id: Any):
    """
    Invalidates cached dashboard summary keys for a company.
    """
    if not company_id:
        return
    RedisDashboardCache().invalidate_company(str(company_id))


def get_dashboard_summary(
    db: Session,
    company_id: Any,
    start_date: date | None = None,
    end_date: date | None = None
) -> dict:
    """
    Calculates aggregated metrics for the manager dashboard.
    """
    cid = uuid.UUID(str(company_id)) if not isinstance(company_id, uuid.UUID) else company_id
    company = db.query(models.Company).filter(models.Company.id == cid).first()
    if not company:
        raise ValueError("Company not found")

    today = date.today()
    defs = company.worklog_definitions or {}

    # 1. Fetch all members (active and inactive, T11) ordered by sort_order
    members = db.query(models.CompanyMember).options(
        joinedload(models.CompanyMember.user)
    ).filter(
        models.CompanyMember.company_id == cid
    ).order_by(
        models.CompanyMember.sort_order.asc(),
        models.CompanyMember.joined_at.asc()
    ).all()

    # 2. Fetch period work logs
    query = db.query(models.WorkLog).options(
        joinedload(models.WorkLog.user)
    ).filter(models.WorkLog.company_id == cid)

    if start_date:
        query = query.filter(models.WorkLog.end_date >= start_date)
    if end_date:
        query = query.filter(models.WorkLog.start_date <= end_date)

    period_logs = query.all()

    # 3. Fetch today's logs specifically
    today_logs = db.query(models.WorkLog).options(
        joinedload(models.WorkLog.user)
    ).filter(
        models.WorkLog.company_id == cid,
        models.WorkLog.start_date <= today,
        models.WorkLog.end_date >= today
    ).all()

    # 4. Compute Period Metrics (totales en Decimal exacto y neto agrupado por trabajador e impuestos, R-TAR-30)
    total_hours = Decimal("0")
    total_gross = Decimal("0")
    unique_days_set = set()
    active_users_set = set()

    period_net_items: list[tuple[Any, Any, Any, Any]] = []
    type_net_items: dict[str, list[tuple[Any, Any, Any, Any]]] = {}
    daily_net_items: dict[str, list[tuple[Any, Any, Any, Any]]] = {}
    user_net_items: dict[str, list[tuple[Any, Any, Any, Any]]] = {}

    type_stats: dict[str, dict] = {}
    daily_stats: dict[str, dict] = {}
    user_period_stats: dict[str, dict] = {}

    for log in period_logs:
        uid_str = str(log.user_id)
        active_users_set.add(uid_str)

        dur = _safe_decimal(log.duration)
        gross = _safe_decimal(log.gross_amount)
        item = (log.user_id, log.gross_amount, log.net_amount, log.calculation_snapshot)
        period_net_items.append(item)

        total_hours += dur
        total_gross += gross

        # Unique days
        if log.start_date:
            unique_days_set.add(str(log.start_date))

        # Type Breakdown
        w_type = log.type or "particular"
        if w_type not in type_stats:
            t_def = defs.get(w_type, {})
            type_stats[w_type] = {
                "type": w_type,
                "label": t_def.get("label", w_type.capitalize()),
                "unit": t_def.get("unit", "hours"),
                "hours": Decimal("0"),
                "gross": Decimal("0"),
                "count": 0,
            }
        type_stats[w_type]["hours"] += dur
        type_stats[w_type]["gross"] += gross
        type_stats[w_type]["count"] += 1
        type_net_items.setdefault(w_type, []).append(item)

        # Daily Breakdown
        d_str = str(log.start_date)
        if d_str not in daily_stats:
            d_obj = log.start_date
            # Day names in Spanish
            d_names = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
            dow = d_obj.weekday()
            daily_stats[d_str] = {
                "date": d_str,
                "day_of_week": dow,
                "day_name": d_names[dow],
                "hours": Decimal("0"),
                "gross": Decimal("0"),
                "count": 0,
            }
        daily_stats[d_str]["hours"] += dur
        daily_stats[d_str]["gross"] += gross
        daily_stats[d_str]["count"] += 1
        daily_net_items.setdefault(d_str, []).append(item)

        # User stats
        if uid_str not in user_period_stats:
            user_period_stats[uid_str] = {
                "hours": Decimal("0"),
                "gross": Decimal("0"),
                "days": set(),
                "count": 0,
                "types": {},
            }
        user_period_stats[uid_str]["hours"] += dur
        user_period_stats[uid_str]["gross"] += gross
        user_period_stats[uid_str]["days"].add(str(log.start_date))
        user_period_stats[uid_str]["count"] += 1
        user_period_stats[uid_str]["types"][w_type] = (
            user_period_stats[uid_str]["types"].get(w_type, Decimal("0")) + dur
        )
        user_net_items.setdefault(uid_str, []).append(item)

    total_net = compute_grouped_net_total(period_net_items)

    # 5. Compute Today's Metrics
    today_hours = Decimal("0")
    today_user_map: dict[str, dict] = {}

    for log in today_logs:
        uid_str = str(log.user_id)
        dur = _safe_decimal(log.duration)
        today_hours += dur

        if uid_str not in today_user_map:
            u = log.user
            today_user_map[uid_str] = {
                "user_id": log.user_id,
                "first_name": u.first_name if u else None,
                "last_name": u.last_name if u else None,
                "email": u.email if u else None,
                "role": "worker",
                "hours": Decimal("0"),
                "logs_count": 0,
            }
        today_user_map[uid_str]["hours"] += dur
        today_user_map[uid_str]["logs_count"] += 1

    # Attach member roles for today's active members
    for m in members:
        uid_str = str(m.user_id)
        if uid_str in today_user_map:
            today_user_map[uid_str]["role"] = m.role.value if hasattr(m.role, "value") else str(m.role)

    today_active_members = [
        {**entry, "hours": float(_round_cents(entry["hours"]))} for entry in today_user_map.values()
    ]

    # 6. Workers Summary respecting strict sort_order
    workers_summary = []
    for m in members:
        uid_str = str(m.user_id)
        u = m.user
        u_stats = user_period_stats.get(
            uid_str,
            {
                "hours": Decimal("0"),
                "gross": Decimal("0"),
                "days": set(),
                "count": 0,
                "types": {},
            },
        )
        u_net = compute_grouped_net_total(user_net_items.get(uid_str, []))

        workers_summary.append({
            "user_id": m.user_id,
            "first_name": u.first_name if u else None,
            "last_name": u.last_name if u else None,
            "email": u.email if u else None,
            "role": m.role.value if hasattr(m.role, "value") else str(m.role),
            "sort_order": m.sort_order if m.sort_order is not None else 1000,
            "is_active": m.is_active,
            "total_hours": float(_round_cents(u_stats["hours"])),
            "total_net": float(u_net),
            "total_gross": float(_round_cents(u_stats["gross"])),
            "unique_days": len(u_stats["days"]),
            "logs_count": u_stats["count"],
            "types_breakdown": {k: float(_round_cents(v)) for k, v in u_stats["types"].items()},
        })

    type_breakdown = [
        {
            "type": entry["type"],
            "label": entry["label"],
            "unit": entry["unit"],
            "hours": float(_round_cents(entry["hours"])),
            "net": float(compute_grouped_net_total(type_net_items.get(w_type, []))),
            "gross": float(_round_cents(entry["gross"])),
            "count": entry["count"],
        }
        for w_type, entry in type_stats.items()
    ]

    # Sort daily breakdown by date
    sorted_daily = [
        {
            "date": entry["date"],
            "day_of_week": entry["day_of_week"],
            "day_name": entry["day_name"],
            "hours": float(_round_cents(entry["hours"])),
            "net": float(compute_grouped_net_total(daily_net_items.get(entry["date"], []))),
            "gross": float(_round_cents(entry["gross"])),
            "count": entry["count"],
        }
        for entry in sorted(daily_stats.values(), key=lambda x: x["date"])
    ]

    return {
        "company_id": company.id,
        "company_name": company.name,
        "start_date": str(start_date) if start_date else "",
        "end_date": str(end_date) if end_date else "",
        "period_metrics": {
            "total_hours": float(_round_cents(total_hours)),
            "total_net": float(total_net),
            "total_gross": float(_round_cents(total_gross)),
            "unique_days": len(unique_days_set),
            "total_logs": len(period_logs),
            "active_members_count": len(active_users_set),
        },
        "today_metrics": {
            "today_hours": float(_round_cents(today_hours)),
            "today_logs_count": len(today_logs),
            "today_active_members_count": len(today_active_members),
            "today_active_members": today_active_members,
        },
        "type_breakdown": type_breakdown,
        "daily_breakdown": sorted_daily,
        "workers_summary": workers_summary,
    }


def get_audit_logs(
    db: Session,
    *,
    company_id: Any = None,
    actor_user_id: Any = None,
    target_user_id: Any = None,
    action: str | None = None,
    from_date: _dt | None = None,
    to_date: _dt | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[models.AuditLog]]:
    query = db.query(models.AuditLog)
    if company_id is not None:
        query = query.filter(models.AuditLog.company_id == company_id)
    if actor_user_id is not None:
        query = query.filter(models.AuditLog.actor_user_id == actor_user_id)
    if target_user_id is not None:
        query = query.filter(models.AuditLog.target_user_id == target_user_id)
    if action is not None:
        query = query.filter(models.AuditLog.action == action)
    if from_date is not None:
        query = query.filter(models.AuditLog.created_at >= from_date)
    if to_date is not None:
        query = query.filter(models.AuditLog.created_at <= to_date)

    total = query.count()
    rows = (
        query.order_by(models.AuditLog.created_at.desc(), models.AuditLog.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return total, rows


def count_purgeable_audit_logs(db: Session, *, before: _dt, excluded_action: str = "audit.purged") -> int:
    """Cuenta los registros de auditoria anteriores a `before`, excluyendo los apuntes de purga."""
    return (
        db.query(models.AuditLog)
        .filter(
            models.AuditLog.created_at < before,
            models.AuditLog.action != excluded_action,
        )
        .count()
    )


def purge_audit_logs(db: Session, *, before: _dt, excluded_action: str = "audit.purged") -> int:
    """Borra los registros anteriores a `before` (salvo los apuntes de purga) sin hacer commit."""
    return (
        db.query(models.AuditLog)
        .filter(
            models.AuditLog.created_at < before,
            models.AuditLog.action != excluded_action,
        )
        .delete(synchronize_session=False)
    )
