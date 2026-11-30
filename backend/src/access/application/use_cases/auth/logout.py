"""Caso de uso: cierre de sesion (lista negra del access token y revocacion del refresh token)."""

from typing import Optional

from src.access.domain.ports.auth_ports import TokenBlacklistPort
from src.access.domain.ports.user_session_repository_port import UserSessionRepositoryPort


class LogoutUseCase:
    def __init__(self, session_repo: UserSessionRepositoryPort, blacklist: TokenBlacklistPort):
        self.session_repo = session_repo
        self.blacklist = blacklist

    async def execute(self, *, access_token: Optional[str], refresh_token: Optional[str]) -> None:
        if access_token:
            self.blacklist.blacklist_access_token(access_token)
        if refresh_token:
            await self.session_repo.revoke_by_refresh_token(refresh_token)
