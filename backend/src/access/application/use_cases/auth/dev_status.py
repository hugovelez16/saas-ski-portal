"""Caso de uso: consultar si el bypass de desarrollo esta activo y el correo configurado."""

from src.access.application.use_cases.auth.models import DevStatusResult
from src.access.domain.ports.auth_ports import DevAuthPort


class GetDevStatusUseCase:
    def __init__(self, dev_auth: DevAuthPort):
        self.dev_auth = dev_auth

    def execute(self) -> DevStatusResult:
        dev_mode = self.dev_auth.is_dev_mode()
        return DevStatusResult(
            dev_bypass=dev_mode,
            email=self.dev_auth.dev_admin_email() if dev_mode else None,
        )
