"""Caso de uso: bypass de inicio de sesion en entorno de desarrollo (R-ACC-12, R-ACC-13)."""

from typing import Optional

from src.access.application.use_cases.auth.issue_session import IssueAuthSessionUseCase
from src.access.application.use_cases.auth.models import AuthTokensResult
from src.access.domain.ports.auth_ports import DevAuthPort
from src.shared.domain.domain_exceptions import UnauthorizedDomainActionException


class DevLoginUseCase:
    def __init__(self, dev_auth: DevAuthPort, issue_session: IssueAuthSessionUseCase):
        self.dev_auth = dev_auth
        self.issue_session = issue_session

    async def execute(self, *, ip_address: Optional[str] = None) -> AuthTokensResult:
        if not self.dev_auth.is_dev_mode():
            raise UnauthorizedDomainActionException("El acceso directo solo está disponible en el entorno de desarrollo.")

        user = self.dev_auth.ensure_dev_admin_user()
        return await self.issue_session.execute(
            user=user,
            device_name="Dev Bypass Auto-Login",
            ip_address=ip_address or "127.0.0.1",
            skip_2fa=True,
        )
