"""crea la tabla company_plan_months

Revision ID: b7e1a0d1001a
Revises: b7e1a0d10019
Create Date: 2026-12-08 10:00:00.000000

Crea `company_plan_months` para los meses activos o inactivos del plan de cada empresa (issue #279).
La clave primaria `(company_id, month)` impide dos filas del mismo mes para una empresa; `month` se guarda
siempre el dia 1. El borrado de la empresa elimina sus meses en cascada.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001a"
down_revision: str | Sequence[str] | None = "b7e1a0d10019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "company_plan_months"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        TABLE_NAME,
        sa.Column(
            "company_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("company_id", "month", name="pk_company_plan_months"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table(TABLE_NAME)
