"""crea la tabla company_monthly_usage

Revision ID: b7e1a0d1001c
Revises: b7e1a0d1001b
Create Date: 2026-12-08 12:00:00.000000

Crea `company_monthly_usage` con el pico mensual de monitores y responsables activos por empresa (issue #280).
La clave primaria `(company_id, month)` guarda una sola fila por empresa y mes; `month` se guarda siempre el dia 1.
El borrado de la empresa elimina sus picos en cascada.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001c"
down_revision: str | Sequence[str] | None = "b7e1a0d1001b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "company_monthly_usage"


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
        sa.Column("peak_monitors", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("peak_managers", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("company_id", "month", name="pk_company_monthly_usage"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table(TABLE_NAME)
