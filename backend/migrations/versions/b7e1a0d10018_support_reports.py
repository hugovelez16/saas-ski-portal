"""crea la tabla support_reports

Revision ID: b7e1a0d10018
Revises: b7e1a0d10017
Create Date: 2026-12-06 10:00:00.000000

Crea `support_reports` para los reportes de soporte enviados desde la aplicacion (issue #59).
El indice `(user_id, created_at)` sostiene el limite por usuario y ventana. Los CHECK fijan los
valores admitidos de `type` ('manual', 'error') y `status` ('nuevo', 'resuelto').
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d10018"
down_revision: str | Sequence[str] | None = "b7e1a0d10017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "support_reports"
IX_USER_CREATED = "ix_support_reports_user_created"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        TABLE_NAME,
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("subject", sa.String(length=200), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("url", sa.String(length=2000), nullable=True),
        sa.Column("technical_detail", postgresql.JSONB(), nullable=True),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'nuevo'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("type IN ('manual', 'error')", name="ck_support_reports_type"),
        sa.CheckConstraint("status IN ('nuevo', 'resuelto')", name="ck_support_reports_status"),
    )
    op.create_index(IX_USER_CREATED, TABLE_NAME, ["user_id", "created_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(IX_USER_CREATED, table_name=TABLE_NAME)
    op.drop_table(TABLE_NAME)
