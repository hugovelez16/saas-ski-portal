"""Puertos de seguridad y correo usados por los casos de uso de usuarios."""

from abc import ABC, abstractmethod


class PasswordHasherPort(ABC):
    @abstractmethod
    def hash(self, plain: str) -> str:
        pass

    @abstractmethod
    def verify(self, plain: str, hashed: str) -> bool:
        pass


class UserMailerPort(ABC):
    @abstractmethod
    async def send_welcome(self, email: str) -> None:
        pass

    @abstractmethod
    async def send_password_reset(self, email: str) -> None:
        pass

    @abstractmethod
    async def send_password_setup(self, email: str) -> None:
        pass


class TwoFactorFailureStorePort(ABC):
    @abstractmethod
    def clear(self, user_id: str) -> None:
        """Borra el contador de intentos fallidos de 2FA del usuario."""
