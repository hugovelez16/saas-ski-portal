"""crea notification_events y company_notification_settings

Revision ID: b7e1a0d1001b
Revises: b7e1a0d1001a
Create Date: 2026-12-08 12:00:00.000000

Crea las tablas de avisos de turno (issue #97, F2 push): `notification_events` (cola y registro de avisos, con
retencion de 90 dias) y `company_notification_settings` (modo automatico o manual, email de respaldo y plantillas
por empresa). El borrado de la empresa elimina sus avisos y ajustes en cascada; el de un usuario elimina sus
avisos como destinatario y deja `created_by` a NULL.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001b"
down_revision: str | Sequence[str] | None = "b7e1a0d1001a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EVENTS_TABLE = "notification_events"
SETTINGS_TABLE = "company_notification_settings"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        EVENTS_TABLE,
        sa.Column("id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "company_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column(
            "target_user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.String(length=500), nullable=False),
        sa.Column("url", sa.String(length=200), nullable=False),
        sa.Column(
            "created_by",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pendiente"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("id", name="pk_notification_events"),
    )
    op.create_index(
        "ix_notification_events_status_created", EVENTS_TABLE, ["status", "created_at"], unique=False
    )
    op.create_index("ix_notification_events_created", EVENTS_TABLE, ["created_at"], unique=False)

    op.create_table(
        SETTINGS_TABLE,
        sa.Column(
            "company_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(length=20), nullable=False, server_default="manual"),
        sa.Column("email_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("templates", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "updated_by",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("company_id", name="pk_company_notification_settings"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table(SETTINGS_TABLE)
    op.drop_index("ix_notification_events_created", table_name=EVENTS_TABLE)
    op.drop_index("ix_notification_events_status_created", table_name=EVENTS_TABLE)
    op.drop_table(EVENTS_TABLE)
