"""crea la tabla push_subscriptions

Revision ID: b7e1a0d10019
Revises: b7e1a0d10018
Create Date: 2026-12-07 10:00:00.000000

Crea `push_subscriptions` para las suscripciones Web Push de usuario (issue #96, Web Push F1).
`endpoint` es unico: repetir el alta reasigna la fila existente. El indice por `user_id` sostiene el
listado y el envio de prueba por usuario.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d10019"
down_revision: str | Sequence[str] | None = "b7e1a0d10018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "push_subscriptions"
IX_USER_ID = "ix_push_subscriptions_user_id"
UQ_ENDPOINT = "uq_push_subscriptions_endpoint"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        TABLE_NAME,
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("user_id", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("p256dh", sa.String(length=255), nullable=False),
        sa.Column("auth", sa.String(length=255), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("endpoint", name=UQ_ENDPOINT),
    )
    op.create_index(IX_USER_ID, TABLE_NAME, ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(IX_USER_ID, table_name=TABLE_NAME)
    op.drop_table(TABLE_NAME)
