"""
CRUD Operations Module.

This module contains functions to interact with the database using the SQLAlchemy session.
It abstracts the database queries for creating, reading, updating, and deleting records.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

import models
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from src.work_log.domain.services.grouped_net_total import compute_grouped_net_total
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
