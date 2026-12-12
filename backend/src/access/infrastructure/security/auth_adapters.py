"""Adaptadores de los puertos de seguridad y correo sobre `auth`, `email_utils` y Redis."""

import auth
import email_utils

from src.access.domain.ports.auth_ports import EmailVerificationMailerPort
from src.access.domain.ports.security_ports import PasswordHasherPort, TwoFactorFailureStorePort, UserMailerPort


class AuthPasswordHasher(PasswordHasherPort):
    def hash(self, plain: str) -> str:
        return auth.get_password_hash(plain)

    def verify(self, plain: str, hashed: str) -> bool:
        return auth.verify_password(plain, hashed)


class EmailUserMailer(UserMailerPort):
    async def send_welcome(self, email: str) -> None:
        await email_utils.send_welcome_email(email, auth.create_reset_token(email))

    async def send_password_reset(self, email: str) -> None:
        await email_utils.send_password_reset_email(email, auth.create_reset_token(email))

    async def send_password_setup(self, email: str) -> None:
        await email_utils.send_password_setup_email(email, auth.create_reset_token(email))


class RedisTwoFactorFailureStore(TwoFactorFailureStorePort):
    def clear(self, user_id: str) -> None:
        auth.redis_manager.delete(f"2fa_fail_{user_id}")


class EmailVerificationMailer(EmailVerificationMailerPort):
    async def send_verification(self, *, email: str, first_name: str, token: str) -> None:
        await email_utils.send_email_verification_email(email, first_name=first_name, token=token)
