"""push_notifications_module

Activa el modulo `push_notifications` (issue #98, F3 push) y lo suscribe (activo, sin vencimiento y sin precio)
a todas las empresas existentes. El modulo ya existe en el catalogo inactivo: lo siembra
b7e1a0d10015_catalog_cleanup_and_company_only_subs. Si ya hay una suscripcion `active` o `trial` para una empresa,
no se duplica. Las empresas nuevas se suscriben al crearse (CreateCompanyUseCase) y al sembrarse (seed.py).

Downgrade: borra solo las suscripciones del modulo y lo deja inactivo (estado previo a esta migracion).
No borra el modulo ni toca las empresas; el downgrade de b7e1a0d10015 es quien lo retira del catalogo.

Revision ID: 5a8e2c1f9d07
Revises: b7e1a0d1001e
Create Date: 2026-12-08 10:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "5a8e2c1f9d07"
down_revision: str | Sequence[str] | None = "b7e1a0d1001e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

MODULE_CODE = "push_notifications"
MODULE_NAME = "Notificaciones push"
MODULE_DESCRIPTION = "Avisos push a los trabajadores: difusiones del manager y avisos de turno."


def upgrade() -> None:
    op.execute(
        f"""
        INSERT INTO app_modules (id, code_name, name, description, is_active, created_at, updated_at)
        VALUES (
            gen_random_uuid(),
            '{MODULE_CODE}',
            '{MODULE_NAME}',
            '{MODULE_DESCRIPTION}',
            true,
            CURRENT_TIMESTAMP,
            CURRENT_TIMESTAMP
        )
        ON CONFLICT (code_name) DO UPDATE SET
            is_active = true,
            name = EXCLUDED.name,
            description = EXCLUDED.description,
            updated_at = CURRENT_TIMESTAMP
        """
    )
    op.execute(
        f"""
        INSERT INTO module_subscriptions (id, module_id, company_id, status, created_at, updated_at)
        SELECT gen_random_uuid(), m.id, c.id, CAST('active' AS subscriptionstatus), CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM companies c
        CROSS JOIN app_modules m
        WHERE m.code_name = '{MODULE_CODE}'
          AND NOT EXISTS (
              SELECT 1
              FROM module_subscriptions s
              WHERE s.module_id = m.id
                AND s.company_id = c.id
                AND s.status IN ('active', 'trial')
          )
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DELETE FROM module_subscriptions
        WHERE module_id IN (SELECT id FROM app_modules WHERE code_name = '{MODULE_CODE}')
        """
    )
    op.execute(
        f"""
        UPDATE app_modules
        SET is_active = false, updated_at = CURRENT_TIMESTAMP
        WHERE code_name = '{MODULE_CODE}'
        """
    )
