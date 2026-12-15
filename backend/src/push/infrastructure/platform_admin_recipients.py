"""Destinatarios de los avisos de plataforma: administradores de plataforma activos (adaptador de
`PlatformAdminRecipientsPort`, issue #467)."""

import models
from sqlalchemy.orm import Session

from src.push.domain.ports.platform_admin_recipients_port import PlatformAdminRecipientsPort


class SqlAlchemyPlatformAdminRecipients(PlatformAdminRecipientsPort):
    def __init__(self, db: Session):
        self.db = db

    async def list_active_admin_ids(self) -> list[str]:
        rows = (
            self.db.query(models.User.id)
            .filter(
                models.User.role == models.UserRole.admin,
                models.User.is_active.is_(True),
            )
            .order_by(models.User.id.asc())
            .all()
        )
        return [str(user_id) for (user_id,) in rows]
