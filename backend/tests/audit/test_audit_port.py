"""Contrato del puerto de auditoria: `commit` es abstracto (#227)."""

import pytest
from src.audit.domain.ports.audit_port import AuditLogPort


class _RecordOnlyAudit(AuditLogPort):
    async def record(self, **kwargs) -> None:
        return None


class _CompleteAudit(AuditLogPort):
    async def record(self, **kwargs) -> None:
        return None

    async def commit(self) -> None:
        return None


def test_audit_port_subclass_without_commit_cannot_be_instantiated():
    """R-AUD-01: la auditoria va en la transaccion del caso de uso; el puerto obliga a definir commit."""
    with pytest.raises(TypeError):
        _RecordOnlyAudit()


def test_audit_port_subclass_with_record_and_commit_can_be_instantiated():
    """R-AUD-01: control positivo: una implementacion completa se instancia y es un AuditLogPort."""
    audit = _CompleteAudit()

    assert isinstance(audit, AuditLogPort)
