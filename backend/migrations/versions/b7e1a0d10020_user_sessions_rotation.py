"""anade user_sessions.previous_refresh_token_hash y rotated_at para la rotacion del refresh token

Revision ID: b7e1a0d10020
Revises: b7e1a0d1001f
Create Date: 2027-01-02 10:00:00.000000

Issue #777: cada refresh valido rota la huella del token y guarda la anterior en
`previous_refresh_token_hash` durante la ventana de gracia (`rotated_at`). Ambas columnas son anulables y
sin default: las sesiones existentes conservan su fila con NULL.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migration_helpers import dependent_views

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d10020"
down_revision: str | Sequence[str] | None = "b7e1a0d1001f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "user_sessions"
COLUMNS = ("previous_refresh_token_hash", "rotated_at")


def upgrade() -> None:
    """Upgrade schema."""
    if op.get_bind().dialect.name == "postgresql":
        # ADD COLUMN toma ACCESS EXCLUSIVE: si no obtiene el bloqueo, falla en vez de encolar logins y refrescos.
        op.execute("SET LOCAL lock_timeout = '5s'")
    op.add_column(TABLE_NAME, sa.Column("previous_refresh_token_hash", sa.String(length=64), nullable=True))
    op.add_column(TABLE_NAME, sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # Se comprueban todas las columnas antes de borrar ninguna para no dejar un downgrade a medias.
        for column in COLUMNS:
            views = dependent_views(bind, TABLE_NAME, column)
            if views:
                raise RuntimeError(
                    f"Las vistas {', '.join(view.name for view in views)} dependen de {TABLE_NAME}.{column} "
                    "y la migracion no puede recrearlas sin la columna. Adaptalas o eliminalas manualmente antes de revertir."
                )
        op.execute("SET LOCAL lock_timeout = '5s'")

    for column in COLUMNS:
        op.drop_column(TABLE_NAME, column)
