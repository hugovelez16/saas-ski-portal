"""Caso de uso: confirmar restablecimiento de contrasena con token de correo de un solo uso."""

from src.access.domain.ports.auth_ports import ResetTokenPort
from src.access.domain.ports.security_ports import PasswordHasherPort
from src.access.domain.ports.user_repository_port import UserRepositoryPort
from src.shared.domain.domain_exceptions import BadRequestException


class ConfirmPasswordResetUseCase:
    def __init__(
        self,
        user_repo: UserRepositoryPort,
        reset_tokens: ResetTokenPort,
        hasher: PasswordHasherPort,
    ):
        self.user_repo = user_repo
        self.reset_tokens = reset_tokens
        self.hasher = hasher

    async def execute(self, *, token: str, new_password: str) -> None:
        email = self.reset_tokens.verify_token(token)
        if not email:
            raise BadRequestException("El enlace de recuperación no es válido o ha caducado.")

        user = await self.user_repo.get_by_email(email)
        if not user:
            # Respuesta uniforme con token invalido (R-ACC-88): no revela si el usuario existe.
            raise BadRequestException("El enlace de recuperación no es válido o ha caducado.")

        # Reclamo atomico antes de cambiar la contrasena: solo una peticion gana el token.
        if not self.reset_tokens.consume_token(token):
            raise BadRequestException("El enlace de recuperación no es válido o ha caducado.")

        # R-ACC-88, #731: si el hash o el guardado fallan, el token no queda consumido y puede reintentarse.
        try:
            hashed_password = self.hasher.hash(new_password)
            # set_password sin keep_refresh_token_hash revoca todas las sesiones activas (R-ACC-88).
            await self.user_repo.set_password(user.id, hashed_password, must_change_password=False)
        except Exception:
            self.reset_tokens.release_token(token)
            raise
