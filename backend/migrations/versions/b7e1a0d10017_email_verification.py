"""anade users.email_verified_at y tabla email_verification_tokens

Revision ID: b7e1a0d10017
Revises: b7e1a0d10016
Create Date: 2026-11-29 15:45:00.000000

Anade la columna `users.email_verified_at` (nullable, timestamptz) rellenando los usuarios
existentes con la fecha de la migracion para no bloquear cuentas previas, y crea la tabla
`email_verification_tokens` con hash SHA-256 unico (`token_hash` de 64 caracteres), caducidad
`expires_at` (timestamptz), `used_at` (timestamptz) y `created_at`.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migration_helpers import dependent_views

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d10017"
down_revision: str | Sequence[str] | None = "b7e1a0d10016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "email_verification_tokens"
IX_USER_ID = "ix_email_verification_tokens_user_id"


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.get_bind().execute(sa.text("UPDATE users SET email_verified_at = CURRENT_TIMESTAMP WHERE email_verified_at IS NULL"))

    op.create_table(
        TABLE_NAME,
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(IX_USER_ID, TABLE_NAME, ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    views = dependent_views(bind, "users", "email_verified_at")
    if views:
        raise RuntimeError(
            f"Las vistas {', '.join(view.name for view in views)} dependen de users.email_verified_at "
            "y la migracion no puede recrearlas sin la columna. Adaptalas o eliminalas manualmente antes de revertir."
        )

    op.drop_index(IX_USER_ID, table_name=TABLE_NAME)
    op.drop_table(TABLE_NAME)
    op.drop_column("users", "email_verified_at")
