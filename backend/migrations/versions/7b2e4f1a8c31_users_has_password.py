"""anade users.has_password para distinguir usuarios con contrasena propia

Revision ID: 7b2e4f1a8c31
Revises: 6a1d0c9e3b52
Create Date: 2026-12-12 16:00:00.000000

Issue #401: anade `users.has_password` (booleano, NOT NULL, server_default true) sin modificar filas
existentes: todos los usuarios previos quedan con `has_password = true` y solo los usuarios nuevos
creados con Google nacen con `has_password = false`.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migration_helpers import dependent_views

# revision identifiers, used by Alembic.
revision: str = "7b2e4f1a8c31"
down_revision: str | Sequence[str] | None = "6a1d0c9e3b52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "users"
COLUMN_NAME = "has_password"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        TABLE_NAME,
        sa.Column(COLUMN_NAME, sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        views = dependent_views(bind, TABLE_NAME, COLUMN_NAME)
        if views:
            raise RuntimeError(
                f"Las vistas {', '.join(view.name for view in views)} dependen de {TABLE_NAME}.{COLUMN_NAME} "
                "y la migracion no puede recrearlas sin la columna. Adaptalas o eliminalas manualmente antes de revertir."
            )

    op.drop_column(TABLE_NAME, COLUMN_NAME)
