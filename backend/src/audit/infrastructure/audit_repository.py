"""
Implementacion de AuditLogPort con SQLAlchemy. Delega en audit.record_audit.

record() no confirma: anade la entrada a la sesion compartida y se confirma junto con la operacion
auditada, porque el commit lo hace el save/delete del repositorio que sigue. Por tanto el caso de uso
debe llamar a audit.record ANTES de save/delete para que ambos se confirmen en la misma transaccion.

commit() confirma la transaccion y se usa solo cuando la auditoria es la unica escritura del caso de uso.
"""

import uuid
from typing import Any, Optional
from uuid import UUID

import audit
from sqlalchemy.orm import Session
from src.audit.domain.ports.audit_port import AuditLogPort
from src.shared.infrastructure.persistence.transaction import commit_or_rollback


class SqlAlchemyAuditLog(AuditLogPort):
    """Registro de auditoria sobre la sesion compartida. record() no confirma; commit() confirma.

    Orden obligatorio en los casos de uso con otras escrituras: audit.record(...) y luego save/delete
    del repositorio. Sin otras escrituras, el caso de uso llama a commit() tras record().
    """

    def __init__(self, db: Session):
        self.db = db

    async def record(
        self,
        *,
        action: str,
        actor_id: Any,
        company_id: Optional[Any] = None,
        target_user_id: Optional[Any] = None,
        old_value: Optional[dict] = None,
        new_value: Optional[dict] = None,
        reason: Optional[str] = None,
        extra: Optional[dict] = None,
    ) -> UUID | None:
        row = audit.record_audit(
            self.db,
            action=action,
            actor_id=actor_id,
            company_id=company_id,
            target_user_id=target_user_id,
            old_value=old_value,
            new_value=new_value,
            reason=reason,
            extra=extra,
        )
        # El id por defecto del modelo se asigna al hacer flush; se fija aqui para devolverlo sin flush.
        if row.id is None:
            row.id = uuid.uuid4()
        return row.id

    async def commit(self) -> None:
        commit_or_rollback(self.db)
