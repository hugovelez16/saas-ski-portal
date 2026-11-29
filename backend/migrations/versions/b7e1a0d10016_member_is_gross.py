"""is_gross por miembro: de rates_config[tipo] a company_members.is_gross

Revision ID: b7e1a0d10016
Revises: b7e1a0d10015
Create Date: 2026-11-28 18:00:00.000000

R-TAR-05 y R-TAR-07 (issue #116). Mueve `is_gross` de cada entrada objeto de
`company_members.rates_config` a la columna `company_members.is_gross boolean NOT NULL DEFAULT false`.

Primero bloquea `company_members` (SHARE ROW EXCLUSIVE) y repara los miembros "mezclados" (entre
sus entradas objeto, `is_gross` es true en unas y no lo es en otras; sin clave o con cualquier
valor distinto de true cuenta como false) con la regla R-TAR-07: el miembro pasa al
`companies.settings.default_is_gross` de su empresa (true solo si es el booleano JSON true) en
todas sus entradas objeto. Por cada miembro reparado inserta en `audit_logs` una fila
`member.rates_changed` (actor NULL) con `old_value`/`new_value` = {"rates_config": ...} y el
motivo, igual que backend/scripts/repair_member_is_gross.py (que queda como consulta opcional con
--dry-run antes de migrar). Si repara alguno, emite un aviso con el numero.

Despues anade la columna, copia el valor comun de cada miembro (false si no tiene entradas o clave)
y quita la clave `is_gross` de cada entrada objeto. Los importes de `work_logs` no se tocan.

La migracion es autocontenida: no importa codigo de la app, para que sea inmutable.

Downgrade: vuelve a escribir `is_gross` (booleano) en cada entrada objeto de `rates_config` desde
la columna y elimina la columna. No deshace la reparacion R-TAR-07 (perdida aceptada: el valor
mezclado original solo queda en `audit_logs.old_value`) ni borra las filas de auditoria.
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

_REPAIR_REASON = (
    "Unificacion de is_gross por miembro (R-TAR-07, issue #116): se aplica el valor por defecto de la empresa"
)

# Repara los miembros mezclados y deja una fila de auditoria por cada uno (misma forma que
# audit.record_audit: actor NULL, old/new = {"rates_config": ...}, extra_data = {}).
_REPAIR_MIXED_SQL = f"""
WITH mixed AS (
    SELECT m.user_id, m.company_id, m.rates_config AS old_rates,
           COALESCE(
               jsonb_typeof(c.settings) = 'object' AND (c.settings -> 'default_is_gross') = 'true'::jsonb,
               false
           ) AS default_is_gross
    FROM company_members m
    LEFT JOIN companies c ON c.id = m.company_id
    WHERE jsonb_typeof(m.rates_config) = 'object'
      AND EXISTS (SELECT 1 FROM jsonb_each(m.rates_config) AS e WHERE {_ENTRY_TRUE})
      AND EXISTS (SELECT 1 FROM jsonb_each(m.rates_config) AS e WHERE {_ENTRY_NOT_TRUE})
),
fixed AS (
    SELECT mixed.*, (
        SELECT jsonb_object_agg(
            e.key,
            CASE WHEN jsonb_typeof(e.value) = 'object'
                 THEN e.value || jsonb_build_object('is_gross', mixed.default_is_gross)
                 ELSE e.value END
        )
        FROM jsonb_each(mixed.old_rates) AS e
    ) AS new_rates
    FROM mixed
),
updated AS (
    UPDATE company_members m SET rates_config = f.new_rates
    FROM fixed f
    WHERE m.user_id = f.user_id AND m.company_id = f.company_id
    RETURNING m.user_id, m.company_id
)
INSERT INTO audit_logs (id, action, actor_user_id, company_id, target_user_id,
                        old_value, new_value, reason, extra_data, created_at)
SELECT gen_random_uuid(), 'member.rates_changed', NULL, f.company_id, f.user_id,
       jsonb_build_object('rates_config', f.old_rates),
       jsonb_build_object('rates_config', f.new_rates),
       :reason, '{{}}'::jsonb, CURRENT_TIMESTAMP
FROM fixed f
JOIN updated u ON u.user_id = f.user_id AND u.company_id = f.company_id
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

    # Evita que una escritura concurrente de tarifas cree un miembro mezclado entre la reparacion y la copia.
    bind.execute(sa.text("LOCK TABLE company_members IN SHARE ROW EXCLUSIVE MODE"))
    repaired = bind.execute(sa.text(_REPAIR_MIXED_SQL), {"reason": _REPAIR_REASON}).rowcount
    if repaired:
        print(
            f"[WARNING] b7e1a0d10016: {repaired} miembros con is_gross mezclado reparados con el valor por "
            "defecto de su empresa (R-TAR-07). Detalle en audit_logs (member.rates_changed)."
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
