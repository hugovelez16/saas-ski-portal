"""crea push_preferences y anade deliver_after y expires_at a notification_events

Revision ID: 6a1d0c9e3b52
Revises: 5a8e2c1f9d07
Create Date: 2026-12-09 10:00:00.000000

Issue #99: preferencias push por membresia (una fila por empresa y usuario; sin fila, push apagado), horas de
silencio y consentimiento. `notification_events` gana `deliver_after` (aviso aplazado por horas de silencio) y
`expires_at` (caducidad del recordatorio de turno). Ambas columnas son nulas: los avisos existentes no cambian.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "6a1d0c9e3b52"
down_revision: str | Sequence[str] | None = "5a8e2c1f9d07"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "push_preferences"
UQ_COMPANY_USER = "uq_push_preferences_company_user"
EVENTS_TABLE = "notification_events"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        TABLE_NAME,
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "company_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("push_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("push_work_logs", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("push_broadcasts", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("quiet_hours", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("consent_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("company_id", "user_id", name=UQ_COMPANY_USER),
    )
    op.add_column(EVENTS_TABLE, sa.Column("deliver_after", sa.DateTime(timezone=True), nullable=True))
    op.add_column(EVENTS_TABLE, sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_work_logs_start_date", "work_logs", ["start_date"])
    op.create_index(
        "ix_notification_events_reminder_lookup", EVENTS_TABLE, ["company_id", "target_user_id", "expires_at"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_notification_events_reminder_lookup", table_name=EVENTS_TABLE)
    op.drop_index("ix_work_logs_start_date", table_name="work_logs")
    op.drop_column(EVENTS_TABLE, "expires_at")
    op.drop_column(EVENTS_TABLE, "deliver_after")
    op.drop_table(TABLE_NAME)
