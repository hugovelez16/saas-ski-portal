"""crea admin_notification_preferences y permite company_id NULL en notification_events

Revision ID: 0a0005026760
Revises: 7b2e4f1a8c31
Create Date: 2026-12-15 10:00:00.000000

Issue #467: preferencias de avisos de plataforma por administrador de plataforma (una fila por usuario; sin fila,
push apagado y correo por defecto). `notification_events.company_id` pasa a nullable: NULL identifica un aviso de
plataforma dirigido al administrador de plataforma. Los avisos de empresa existentes no cambian.

El downgrade borra antes los avisos de plataforma (company_id NULL), porque no pueden existir con la columna
obligatoria.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0a0005026760"
down_revision: str | Sequence[str] | None = "7b2e4f1a8c31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "admin_notification_preferences"
EVENTS_TABLE = "notification_events"


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column(EVENTS_TABLE, "company_id", existing_type=sa.UUID(as_uuid=True), nullable=True)
    op.create_table(
        TABLE_NAME,
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
            nullable=False,
        ),
        sa.Column("push_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("push_support_reports", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("push_registrations", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("push_operational_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("email_support_reports", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("email_operational_alerts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("quiet_hours", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("DELETE FROM notification_events WHERE company_id IS NULL")
    op.alter_column(EVENTS_TABLE, "company_id", existing_type=sa.UUID(as_uuid=True), nullable=False)
    op.drop_table(TABLE_NAME)
