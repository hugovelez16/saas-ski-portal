"""Fin de suplantacion compartido por stop-impersonation y logout (R-ACC-67, #242)."""

from typing import Optional

from audit import AuditAction

from src.access.domain.ports.auth_ports import TokenBlacklistPort, TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort


async def end_impersonation(
    *,
    access_token: Optional[str],
    refresh_token: Optional[str],
    token_service: TokenServicePort,
    blacklist: TokenBlacklistPort,
    user_repo: UserRepositoryPort,
    audit_log: AuditLogPort,
) -> tuple[Optional[tuple[str, str]], list[str]]:
    """Audita y cierra la suplantacion si los tokens la representan.

    Devuelve (impersonation_ids, impersonation_tokens): ids (admin, objetivo) del primer token valido y los
    tokens de suplantacion presentes. Sin tokens de suplantacion no hace nada.
    """
    # Un unico extract por token: el primero valido (en orden access, refresh) fija admin y objetivo.
    ids_by_token = {
        t: token_service.extract_impersonation_ids([t]) for t in (access_token, refresh_token) if t
    }
    impersonation_tokens = [t for t, ids in ids_by_token.items() if ids is not None]
    impersonation_ids = next((ids for ids in ids_by_token.values() if ids is not None), None)
    # R-ACC-67: el jti en la lista negra marca la suplantacion como terminada; si ya lo estaba, no se
    # vuelve a auditar.
    already_ended = any(blacklist.is_blacklisted(t) for t in impersonation_tokens)
    if impersonation_ids is not None and not already_ended:
        admin_id, target_id = impersonation_ids
        admin_exists = await user_repo.get_by_id(admin_id) is not None
        await audit_log.record(
            action=AuditAction.IMPERSONATION_ENDED,
            actor_id=admin_id if admin_exists else None,
            target_user_id=target_id,
        )
        await audit_log.commit()

    # La lista negra se aplica siempre que haya tokens de suplantacion (es idempotente): un refresh nuevo
    # debe quedar invalidado aunque el access ya estuviera registrado y no se audite de nuevo.
    if impersonation_tokens:
        min_ttl = token_service.refresh_token_max_age_seconds()
        for token in impersonation_tokens:
            blacklist.blacklist_access_token(token, min_ttl=min_ttl)

    return impersonation_ids, impersonation_tokens
