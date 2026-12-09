"""API v2: escritura de turnos. Autorizacion en el router (`routers.deps`, `access_policy`); logica en casos de uso.

Tras cada escritura correcta se encolan los avisos de turno (issue #97). El aviso nunca cambia la respuesta.
"""

import logging
from uuid import UUID

import access_policy
import auth
from access_policy import PolicyError
from contracts import MissingWorklogDatesError, MissingWorklogUnitError
from database import get_db
from fastapi import APIRouter, Body, Depends
from src.push.application.use_cases.enqueue_work_log_notifications import WorkLogNoticeItem
from src.push.domain.entities.notification_event import (
    KIND_WORK_LOG_ASSIGNED,
    KIND_WORK_LOG_CANCELLED,
    KIND_WORK_LOG_CHANGED,
)
from src.shared.domain.domain_exceptions import (
    BadRequestException,
    EntityNotFoundException,
    ValidationDomainException,
)
from src.work_log.domain.entities.work_log import WorkLog
from src.work_log.domain.errors import MissingRateError, UnknownWorkLogTypeError

from routers import deps
from routers.v2 import push_deps
from routers.v2 import work_log_deps as wl_deps
from routers.v2 import work_log_schemas as schemas

router = APIRouter(prefix="/work-logs", tags=["v2-work-logs"])
logger = logging.getLogger(__name__)

_COMPANY_VIEW_ROLES = (access_policy.ROLE_MANAGER, access_policy.ROLE_PLATFORM_ADMIN)
MSG_WORK_LOG_NOT_FOUND = "Work log not found"
MSG_OWNER_OR_COMPANY_CHANGE = "No se puede cambiar la empresa ni el usuario de un turno"


def _work_log_not_found(current_user) -> Exception:
    """Anti-enumeracion [P-5]: quien no es PA recibe el mismo 403 para un turno inexistente que para uno ajeno."""
    if deps.acting_platform_admin(current_user):
        return EntityNotFoundException(MSG_WORK_LOG_NOT_FOUND)
    return PolicyError(403, access_policy.MSG_NO_ACCESS)


def _authorize_work_log_write(db, current_user, log: WorkLog) -> str:
    """Valida que el usuario puede escribir sobre el turno y devuelve su rol efectivo."""
    is_owner = str(log.user_id) == str(current_user.id)
    if log.company_id is None:
        # Turno sin empresa: solo el PA o el propietario
        if deps.acting_platform_admin(current_user):
            return access_policy.ROLE_PLATFORM_ADMIN
        if not is_owner:
            raise PolicyError(403, access_policy.MSG_FORBIDDEN)
        return access_policy.ROLE_WORKER

    ctx = deps.authorize(db, current_user, log.company_id, min_role=access_policy.ROLE_WORKER)
    access_policy.can_write_work_log(role=ctx.role, is_managed=ctx.is_managed, is_owner=is_owner)
    return ctx.role


async def _load_writable(db, current_user, work_log_repo, work_log_id: UUID) -> tuple[WorkLog, str]:
    log = await work_log_repo.get_by_id(str(work_log_id))
    if log is None:
        raise _work_log_not_found(current_user)
    return log, _authorize_work_log_write(db, current_user, log)


def _check_edit_scope(role: str, log: WorkLog, body: schemas.WorkLogUpdateIn, apply_to_group: bool, recalc: bool):
    # Solo manager y PA aplican a todo el grupo (R-TUR-06) o recalculan con la tarifa vigente (R-TUR-20)
    if (apply_to_group or recalc) and role not in _COMPANY_VIEW_ROLES:
        raise PolicyError(403, access_policy.MSG_FORBIDDEN)
    # R-TUR-02: empresa y usuario de un turno no cambian; se aceptan solo si coinciden con los actuales
    if (body.user_id is not None and str(body.user_id) != str(log.user_id)) or (
        body.company_id is not None and str(body.company_id) != str(log.company_id)
    ):
        raise PolicyError(422, MSG_OWNER_OR_COMPANY_CHANGE)


def _type_value(work_type) -> str:
    return getattr(work_type, "value", work_type)


def _notice_item(target_user_id, log: WorkLog) -> WorkLogNoticeItem:
    return WorkLogNoticeItem(
        target_user_id=str(target_user_id),
        work_type=_type_value(log.type),
        start_date=log.start_date,
        end_date=log.end_date,
        start_time=log.start_time,
    )


async def _notify(notify, current_user, company_id, kind: str, items: list[WorkLogNoticeItem]) -> None:
    """Encola los avisos (#97). Un fallo solo se registra: la respuesta del turno no cambia."""
    try:
        await notify.execute(
            actor_user_id=str(current_user.id),
            company_id=str(company_id),
            kind=kind,
            items=items,
            actor_is_platform_admin=deps.acting_platform_admin(current_user),
            read_only_view=bool(getattr(current_user, "view_as", None)),
        )
    except Exception:
        logger.exception("No se pudieron encolar los avisos de turno (empresa %s)", company_id)


async def _notify_changed(notify, work_log_repo, current_user, log: WorkLog, saved: WorkLog, apply_to_group: bool):
    """Avisa de la edicion: al turno editado o, con `apply_to_group`, a cada turno del grupo (#97)."""
    try:
        items = [_notice_item(log.user_id, saved)]
        if apply_to_group and log.group_id:
            group = await work_log_repo.list_group(str(log.company_id), log.group_id)
            items = [_notice_item(item.user_id, item) for item in group]
        await notify.execute(
            actor_user_id=str(current_user.id),
            company_id=str(log.company_id),
            kind=KIND_WORK_LOG_CHANGED,
            items=items,
            actor_is_platform_admin=deps.acting_platform_admin(current_user),
            read_only_view=bool(getattr(current_user, "view_as", None)),
        )
    except Exception:
        logger.exception("No se pudieron encolar los avisos de turno (empresa %s)", log.company_id)


@router.post("", response_model=schemas.WorkLogOut, status_code=201)
async def create_work_log(
    body: schemas.WorkLogCreateIn,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(wl_deps.get_create_work_log_use_case),
    notify=Depends(push_deps.get_enqueue_work_log_notifications_use_case),
):
    ctx = deps.authorize(db, current_user, body.company_id, min_role=access_policy.ROLE_WORKER)
    # T2: worker solo en empresa autonoma y para si mismo; manager y PA siempre
    access_policy.can_write_work_log(
        role=ctx.role, is_managed=ctx.is_managed, is_owner=str(body.user_id) == str(current_user.id)
    )
    # T1: el usuario del turno debe ser miembro activo de la empresa (tambien para el PA)
    deps.require_active_member(db, body.user_id, body.company_id)

    try:
        result = await use_case.execute(data=body.model_dump())
    except (MissingWorklogUnitError, MissingWorklogDatesError):
        raise
    except (MissingRateError, UnknownWorkLogTypeError, ValueError) as e:
        raise BadRequestException(str(e)) from e
    await _notify(
        notify,
        current_user,
        result.log.company_id,
        KIND_WORK_LOG_ASSIGNED,
        [_notice_item(body.user_id, result.log)],
    )
    return schemas.work_log_out(result.log, result.warnings)


@router.post("/bulk", response_model=schemas.WorkLogOut, status_code=201)
async def create_work_log_bulk(
    body: schemas.WorkLogBulkCreateIn,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    use_case=Depends(wl_deps.get_create_work_log_bulk_use_case),
    notify=Depends(push_deps.get_enqueue_work_log_notifications_use_case),
):
    """Alta masiva (manager y PA). Devuelve el primer turno creado con los avisos de todo el lote."""
    deps.authorize(db, current_user, body.company_id, min_role=access_policy.ROLE_MANAGER)
    # T1: un solo usuario invalido rechaza todo el lote antes de crear ningun turno
    for user_id in body.user_ids:
        deps.require_active_member(db, user_id, body.company_id)

    try:
        result = await use_case.execute(data=body.model_dump())
    except (MissingWorklogUnitError, MissingWorklogDatesError):
        raise
    except (MissingRateError, UnknownWorkLogTypeError, ValueError) as e:
        raise BadRequestException(str(e)) from e
    targets = list(dict.fromkeys(str(user_id) for user_id in body.user_ids))
    await _notify(
        notify,
        current_user,
        result.log.company_id,
        KIND_WORK_LOG_ASSIGNED,
        [_notice_item(user_id, result.log) for user_id in targets],
    )
    return schemas.work_log_out(result.log, result.warnings)


@router.post("/{work_log_id}/recalculate-preview", response_model=schemas.WorkLogRecalculatePreviewOut)
async def preview_work_log_recalculation(
    work_log_id: UUID,
    body: schemas.WorkLogUpdateIn | None = Body(default=None),
    apply_to_group: bool = False,
    recalculate_with_current_rates: bool = True,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    work_log_repo=Depends(wl_deps.get_work_log_repository),
    use_case=Depends(wl_deps.get_preview_work_log_recalculation_use_case),
):
    """Previsualiza el importe actual frente al nuevo (R-TUR-20, R-TUR-21), sin persistir cambios."""
    log, role = await _load_writable(db, current_user, work_log_repo, work_log_id)
    payload = body or schemas.WorkLogUpdateIn()
    _check_edit_scope(role, log, payload, apply_to_group, recalculate_with_current_rates)

    try:
        preview = await use_case.execute(
            work_log_id=str(work_log_id),
            company_id=log.company_id,
            changes=payload.model_dump(exclude_unset=True),
            apply_to_group=apply_to_group,
            recalculate_with_current_rates=recalculate_with_current_rates,
        )
    except (MissingWorklogUnitError, MissingWorklogDatesError):
        raise
    except EntityNotFoundException as e:
        raise _work_log_not_found(current_user) from e
    except (MissingRateError, UnknownWorkLogTypeError) as e:
        raise BadRequestException(str(e)) from e
    except ValueError as e:
        raise ValidationDomainException(str(e)) from e
    return schemas.WorkLogRecalculatePreviewOut(**preview)


@router.put("/{work_log_id}", response_model=schemas.WorkLogOut)
async def update_work_log(
    work_log_id: UUID,
    body: schemas.WorkLogUpdateIn,
    apply_to_group: bool = False,
    recalculate_with_current_rates: bool = False,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    work_log_repo=Depends(wl_deps.get_work_log_repository),
    use_case=Depends(wl_deps.get_update_work_log_use_case),
    notify=Depends(push_deps.get_enqueue_work_log_notifications_use_case),
):
    log, role = await _load_writable(db, current_user, work_log_repo, work_log_id)
    _check_edit_scope(role, log, body, apply_to_group, recalculate_with_current_rates)

    try:
        result = await use_case.execute(
            work_log_id=str(work_log_id),
            company_id=log.company_id,
            changes=body.model_dump(exclude_unset=True),
            apply_to_group=apply_to_group,
            recalculate_with_current_rates=recalculate_with_current_rates,
        )
    except (MissingWorklogUnitError, MissingWorklogDatesError):
        raise
    except EntityNotFoundException as e:
        raise _work_log_not_found(current_user) from e
    except (MissingRateError, UnknownWorkLogTypeError) as e:
        raise BadRequestException(str(e)) from e
    except ValueError as e:
        raise ValidationDomainException(str(e)) from e
    await _notify_changed(notify, work_log_repo, current_user, log, result.log, apply_to_group)
    return schemas.work_log_out(result.log, result.warnings)


@router.delete("/{work_log_id}")
async def delete_work_log(
    work_log_id: UUID,
    db=Depends(get_db),
    current_user=Depends(auth.get_verified_user),
    work_log_repo=Depends(wl_deps.get_work_log_repository),
    use_case=Depends(wl_deps.get_delete_work_log_use_case),
    notify=Depends(push_deps.get_enqueue_work_log_notifications_use_case),
):
    log, _ = await _load_writable(db, current_user, work_log_repo, work_log_id)
    # El aviso de anulacion se prepara antes de borrar: el turno ya no existira despues.
    cancelled = _notice_item(log.user_id, log)
    try:
        await use_case.execute(work_log_id=str(work_log_id), company_id=log.company_id)
    except EntityNotFoundException as e:
        raise _work_log_not_found(current_user) from e
    await _notify(notify, current_user, log.company_id, KIND_WORK_LOG_CANCELLED, [cancelled])
    return {"ok": True}
