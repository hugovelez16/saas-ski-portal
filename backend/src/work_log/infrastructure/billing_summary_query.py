"""
Consulta de facturacion por usuario y tipo (#232). Usa la funcion SQL get_billing_summary de PostgreSQL
(la funcion en base de datos no se toca).
"""

from sqlalchemy import text
from sqlalchemy.orm import Session

BILLING_SUMMARY_SQL = text("""
    SELECT user_id, first_name, last_name, email, type,
           total_hours, total_net, total_gross, unique_days, logs_count,
           is_active, user_total_net
    FROM get_billing_summary(:company_id, :start_date, :end_date)
""")


def query_billing_summary(db: Session, company_id: str, start_date, end_date) -> list:
    """Filas crudas de get_billing_summary para la empresa y el rango."""
    return db.execute(
        BILLING_SUMMARY_SQL,
        {"company_id": str(company_id), "start_date": start_date, "end_date": end_date},
    ).fetchall()
