"""Adaptadores de las difusiones (issue #98): limite con Redis, miembros activos y guardia del modulo.

El limite sigue el patron de `src/support/infrastructure/support_rate_limiter.py`: si Redis no responde, se permite.
La guardia usa la misma vigencia de suscripcion (`live_subscription_clauses`) que el repositorio de modulos.
"""

import uuid
from datetime import UTC, datetime

import models
from redis_config import redis_manager
from sqlalchemy.orm import Session

from src.module.infrastructure.module_repository import live_subscription_clauses
from src.push.domain.notification_policy import BROADCAST_LIMIT_PER_HOUR, BROADCAST_WINDOW_SECONDS, MODULE_CODE
from src.push.domain.ports.broadcast_ports import (
    BroadcastRateLimiterPort,
    BroadcastRecipientsPort,
    PushModuleGuardPort,
)

KEY_PREFIX = "push_broadcast:rate:"


class RedisBroadcastRateLimiter(BroadcastRateLimiterPort):
    def __init__(self, limit: int = BROADCAST_LIMIT_PER_HOUR, window_seconds: int = BROADCAST_WINDOW_SECONDS):
        self.limit = limit
        self.window_seconds = window_seconds

    async def allow(self, company_id: str) -> bool:
        count = redis_manager.incr_with_expire(f"{KEY_PREFIX}{company_id}", self.window_seconds)
        if count is None:
            # Redis caido: no se bloquea la difusion.
            return True
        return count <= self.limit


class SqlAlchemyBroadcastRecipients(BroadcastRecipientsPort):
    def __init__(self, db: Session):
        self.db = db

    async def active_member_ids(self, company_id: str) -> set[str]:
        rows = (
            self.db.query(models.CompanyMember.user_id)
            .filter(
                models.CompanyMember.company_id == uuid.UUID(str(company_id)),
                models.CompanyMember.is_active.is_(True),
            )
            .all()
        )
        return {str(user_id) for (user_id,) in rows}


class SqlAlchemyPushModuleGuard(PushModuleGuardPort):
    """Modulo activo en el catalogo y suscripcion vigente de la empresa. No mira si la empresa esta suspendida:
    eso lo deciden los casos de uso (R-ACC-19), y el PA sobre una empresa suspendida si debe avisar."""

    def __init__(self, db: Session):
        self.db = db

    async def company_has_push_module(self, company_id: str) -> bool:
        cid = uuid.UUID(str(company_id))
        module = self.db.query(models.AppModule).filter(models.AppModule.code_name == MODULE_CODE).first()
        if module is None or not module.is_active:
            return False
        live_sub = (
            self.db.query(models.ModuleSubscription.id)
            .filter(
                models.ModuleSubscription.company_id == cid,
                models.ModuleSubscription.module_id == module.id,
                *live_subscription_clauses(datetime.now(UTC)),
            )
            .first()
        )
        return live_sub is not None
