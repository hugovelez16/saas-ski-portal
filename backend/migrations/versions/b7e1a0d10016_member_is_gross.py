"""is_gross por miembro: de rates_config[tipo] a company_members.is_gross

Revision ID: b7e1a0d10016
Revises: b7e1a0d10015
Create Date: 2026-11-28 18:00:00.000000

R-TAR-05 y R-TAR-07 (issue #116). Mueve `is_gross` de cada entrada objeto de
`company_members.rates_config` a la columna `company_members.is_gross boolean NOT NULL DEFAULT false`.

Antes de escribir nada cuenta los miembros "mezclados" (entre sus entradas objeto, `is_gross` es
true en unas y no lo es en otras; sin clave o con cualquier valor distinto de true cuenta como
false). Si hay alguno aborta sin cambiar nada: la reparacion es del script
backend/scripts/repair_member_is_gross.py, que se ejecuta antes de migrar.

Despues anade la columna, copia el valor comun de cada miembro (false si no tiene entradas o clave)
y quita la clave `is_gross` de cada entrada objeto. Los importes de `work_logs` no se tocan.

La migracion es autocontenida: no importa codigo de la app, para que sea inmutable.

Downgrade: vuelve a escribir `is_gross` (booleano) en cada entrada objeto de `rates_config` desde
la columna y elimina la columna.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from migration_helpers import dependent_views

# revision identifiers, used by Alembic.
revision: str = "b7e1a0d10016"
down_revision: str | Sequence[str] | None = "b7e1a0d10015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Entrada objeto de rates_config con is_gross exactamente true / distinto de true (incluye clave ausente).
_ENTRY_TRUE = "jsonb_typeof(e.value) = 'object' AND (e.value -> 'is_gross') = 'true'::jsonb"
_ENTRY_NOT_TRUE = "jsonb_typeof(e.value) = 'object' AND (e.value -> 'is_gross') IS DISTINCT FROM 'true'::jsonb"

_COUNT_MIXED_SQL = f"""
SELECT count(*) FROM company_members m
WHERE jsonb_typeof(m.rates_config) = 'object'
  AND EXISTS (SELECT 1 FROM jsonb_each(m.rates_config) AS e WHERE {_ENTRY_TRUE})
  AND EXISTS (SELECT 1 FROM jsonb_each(m.rates_config) AS e WHERE {_ENTRY_NOT_TRUE})
"""

_COPY_SQL = f"""
UPDATE company_members m SET is_gross = true
WHERE jsonb_typeof(m.rates_config) = 'object'
  AND EXISTS (SELECT 1 FROM jsonb_each(m.rates_config) AS e WHERE {_ENTRY_TRUE})
"""

_STRIP_SQL = """
UPDATE company_members m SET rates_config = (
    SELECT jsonb_object_agg(
        e.key,
        CASE WHEN jsonb_typeof(e.value) = 'object' THEN e.value - 'is_gross' ELSE e.value END
    )
    FROM jsonb_each(m.rates_config) AS e
)
WHERE jsonb_typeof(m.rates_config) = 'object' AND m.rates_config <> '{}'::jsonb
"""

_RESTORE_SQL = """
UPDATE company_members m SET rates_config = (
    SELECT jsonb_object_agg(
        e.key,
        CASE WHEN jsonb_typeof(e.value) = 'object'
             THEN e.value || jsonb_build_object('is_gross', m.is_gross)
             ELSE e.value END
    )
    FROM jsonb_each(m.rates_config) AS e
)
WHERE jsonb_typeof(m.rates_config) = 'object' AND m.rates_config <> '{}'::jsonb
"""


def upgrade() -> None:
    """Upgrade schema."""
    bind = op.get_bind()

    # Evita que una escritura concurrente de tarifas cree un miembro mezclado entre el control y la copia.
    bind.execute(sa.text("LOCK TABLE company_members IN SHARE ROW EXCLUSIVE MODE"))
    mixed = bind.execute(sa.text(_COUNT_MIXED_SQL)).scalar_one()
    if mixed:
        raise RuntimeError(
            f"Hay {mixed} miembros con is_gross mezclado entre los tipos de tarifa de rates_config "
            "(R-TAR-07). La migracion no los repara: ejecuta antes "
            "`python3 -m scripts.repair_member_is_gross` (primero --dry-run y despues --apply con --backup-dir)."
        )

    op.add_column(
        "company_members",
        sa.Column("is_gross", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    bind.execute(sa.text(_COPY_SQL))
    bind.execute(sa.text(_STRIP_SQL))


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()

    views = dependent_views(bind, "company_members", "is_gross")
    if views:
        raise RuntimeError(
            f"Las vistas {', '.join(view.name for view in views)} dependen de company_members.is_gross "
            "y la migracion no puede recrearlas sin la columna. Adaptalas o eliminalas manualmente antes de revertir."
        )

    bind.execute(sa.text(_RESTORE_SQL))
    op.drop_column("company_members", "is_gross")
