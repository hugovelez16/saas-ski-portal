"""Caso de uso: edicion de empresa y ajustes (autorizacion decidida por el router)."""

import copy
from typing import Any, Dict, Optional

from contracts import CompanySettings, PlatformSettings

from src.audit.domain.ports.audit_port import AuditLogPort
from src.company.application.use_cases.common import COMPANY_EVENT_ACTIONS, MSG_COMPANY_NOT_FOUND, company_event
from src.company.domain.entities.company import Company
from src.company.domain.ports.company_repository_port import CompanyRepositoryPort
from src.shared.domain.domain_exceptions import ConflictException, EntityNotFoundException


def _normalize_option(option: Any) -> Any:
    """Forma comparable de un plus: cadena -> {name, per_unit: False}; objeto sin per_unit -> per_unit False (R-TAR-17)."""
    if isinstance(option, str):
        return {"name": option, "per_unit": False}
    if isinstance(option, dict) and "per_unit" not in option:
        return {**option, "per_unit": False}
    return option


def _normalize_for_diff(field_name: str, value: Any) -> Any:
    """Normaliza defaults de campos JSON para detectar guardados sin cambios reales (R-EMP-16)."""
    if field_name == "settings":
        return CompanySettings.from_db(value).model_dump(mode="json")
    if field_name == "platform_settings":
        return PlatformSettings.from_db(value).model_dump(mode="json")
    if field_name == "worklog_definitions" and isinstance(value, dict):
        normalized: Dict[str, Any] = {}
        for key, raw_def in value.items():
            if not isinstance(raw_def, dict):
                normalized[key] = raw_def
                continue
            item = dict(raw_def)
            item.setdefault("options", [])
            item.setdefault("is_active", True)
            if isinstance(item["options"], list):
                item["options"] = [_normalize_option(option) for option in item["options"]]
            normalized[key] = item
        return normalized
    return value


class UpdateCompanyUseCase:
    def __init__(self, company_repo: CompanyRepositoryPort, audit_log: AuditLogPort):
        self.company_repo = company_repo
        self.audit_log = audit_log

    async def execute(
        self,
        *,
        actor_id: str,
        company_id: str,
        changes: Dict[str, Any],
        reason: Optional[str] = None,
    ) -> Company:
        """`changes` contiene solo los campos enviados (JSON plano).

        - Sin cambios reales (incluido `{}` o mismos valores): devuelve la empresa sin modificar nada ni auditar (R-EMP-16).
        - Las claves de `worklog_definitions` son inmutables (R-EMP-40): sustituir una clave por otra
          se procesa como baja de la clave anterior mas alta de la nueva. Si la clave eliminada tiene
          turnos en BD se rechaza con 409; si tiene 0 turnos, limpia sus tarifas asociadas en `rates_config` (R-EMP-41).
        """
        company = await self.company_repo.get_by_id(company_id)
        if company is None:
            raise EntityNotFoundException(MSG_COMPANY_NOT_FOUND)

        diffs = []
        for field_name in COMPANY_EVENT_ACTIONS:
            if field_name not in changes:
                continue
            old_value = getattr(company, field_name)
            new_value = changes[field_name]
            if _normalize_for_diff(field_name, old_value) != _normalize_for_diff(field_name, new_value):
                diffs.append((field_name, old_value, new_value))
        if not diffs:
            return company

        removed_types: list[str] = []
        for field_name, old_value, new_value in diffs:
            if field_name == "worklog_definitions":
                old_defs = old_value if isinstance(old_value, dict) else {}
                new_defs = new_value if isinstance(new_value, dict) else {}
                removed_types = [key for key in old_defs if key not in new_defs]
                if removed_types:
                    counts = await self.company_repo.count_work_logs_by_types(company_id, removed_types)
                    blocked = [(shift_type, count) for shift_type, count in counts.items() if count > 0]
                    if blocked:
                        shift_type, count = blocked[0]
                        raise ConflictException(
                            f"No se puede borrar el tipo de turno '{shift_type}' porque tiene {count} turnos "
                            "registrados; puedes desactivarlo"
                        )

        for field_name, old_value, new_value in diffs:
            await self.audit_log.record(
                action=company_event(field_name, new_value),
                actor_id=actor_id,
                company_id=company.id,
                old_value={field_name: old_value},
                new_value={field_name: new_value},
                reason=reason if field_name == "is_active" else None,
            )
        for field_name, _old_value, new_value in diffs:
            setattr(company, field_name, copy.deepcopy(new_value))
        saved = await self.company_repo.save(company)
        if removed_types:
            await self.company_repo.remove_shift_types_from_rates(company_id, removed_types)
        return saved
