"""liga la cuenta de usuario al sub de Google

Revision ID: b7e1a0d1001d
Revises: b7e1a0d1001c
Create Date: 2026-12-08 12:30:00.000000

Anade `users.google_sub` (identificador estable `sub` de Google, issue #272), nulo por defecto, con restriccion unica.
No se migran datos: las cuentas existentes se ligan en su primer acceso con Google.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001d"
down_revision: str | Sequence[str] | None = "b7e1a0d1001c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "users"
COLUMN_NAME = "google_sub"
CONSTRAINT_NAME = "uq_users_google_sub"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(TABLE_NAME, sa.Column(COLUMN_NAME, sa.String(), nullable=True))
    op.create_unique_constraint(CONSTRAINT_NAME, TABLE_NAME, [COLUMN_NAME])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(CONSTRAINT_NAME, TABLE_NAME, type_="unique")
    op.drop_column(TABLE_NAME, COLUMN_NAME)
