"""crea la tabla calendar_feed_tokens

Revision ID: b7e1a0d1001e
Revises: b7e1a0d1001d
Create Date: 2026-12-08 13:00:00.000000

Crea `calendar_feed_tokens` para el feed iCal por membresia (issue #128). Una fila por par (usuario, empresa),
clave primaria compuesta. Solo se guarda `token_hash` (sha256 del token en claro, que nunca se persiste).
La FK compuesta exige una membresia existente en `company_members` y se borra en cascada con ella.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d1001e"
down_revision: str | Sequence[str] | None = "b7e1a0d1001d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_NAME = "calendar_feed_tokens"
PK_NAME = "pk_calendar_feed_tokens"
UQ_TOKEN_HASH = "uq_calendar_feed_tokens_token_hash"
FK_MEMBER = "fk_calendar_feed_tokens_member"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        TABLE_NAME,
        sa.Column("user_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", sa.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("user_id", "company_id", name=PK_NAME),
        sa.UniqueConstraint("token_hash", name=UQ_TOKEN_HASH),
        sa.ForeignKeyConstraint(
            ["user_id", "company_id"],
            ["company_members.user_id", "company_members.company_id"],
            name=FK_MEMBER,
            ondelete="CASCADE",
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table(TABLE_NAME)
