"""Caso de uso: cierre de sesion (lista negra del access token y revocacion del refresh token).

Si los tokens son de suplantacion, el cierre tambien termina la suplantacion: se audita su fin una sola vez
y ambos tokens quedan en la lista negra (R-ACC-67, #242). La sesion de respaldo del PA guardada durante
una suplantacion (R-ACC-52) tambien se invalida al cerrar sesion (#264).
"""

from typing import Optional

from src.access.application.use_cases.auth.impersonation_end import end_impersonation
from src.access.domain.ports.auth_ports import TokenBlacklistPort, TokenServicePort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort
from src.audit.domain.ports.audit_port import AuditLogPort


class LogoutUseCase:
    def __init__(
        self,
        session_repo: UserSessionRepositoryPort,
        blacklist: TokenBlacklistPort,
        token_service: TokenServicePort,
        user_repo: UserRepositoryPort,
        audit_log: AuditLogPort,
    ):
        self.session_repo = session_repo
        self.blacklist = blacklist
        self.token_service = token_service
        self.user_repo = user_repo
        self.audit_log = audit_log

    async def execute(
        self,
        *,
        access_token: Optional[str],
        refresh_token: Optional[str],
        admin_access_token: Optional[str] = None,
        admin_refresh_token: Optional[str] = None,
    ) -> None:
        _, impersonation_tokens = await end_impersonation(
            access_token=access_token,
            refresh_token=refresh_token,
            token_service=self.token_service,
            blacklist=self.blacklist,
            user_repo=self.user_repo,
            audit_log=self.audit_log,
        )
        if access_token and access_token not in impersonation_tokens:
            self.blacklist.blacklist_access_token(access_token)
        if refresh_token:
            await self.session_repo.revoke_by_refresh_token(refresh_token)
        # Sesion de respaldo del PA guardada durante la suplantacion (R-ACC-52, #264).
        if admin_access_token:
            self.blacklist.blacklist_access_token(admin_access_token)
        if admin_refresh_token:
            await self.session_repo.revoke_by_refresh_token(admin_refresh_token)
